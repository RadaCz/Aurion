#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""F6 human-acceptance driver: walk páteř 1→7 on the LIVE play stack (EN + CS).

Assumes `AURION.cmd play` already serves http://127.0.0.1:8080.
Writes reports/playtests/HUMAN_ACCEPTANCE_F6_RESULT.json (+ updates the md table).
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "playtests" / "HUMAN_ACCEPTANCE_F6_RESULT.json"
BASE = "http://127.0.0.1:8080"

try:
    from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
except ImportError as e:  # pragma: no cover
    raise SystemExit(f"playwright required: {e}") from e

# Specific error tuple (ops scope forbids `except Exception`/`except BaseException`, mirroring
# play_html_browser_gate_v1). Playwright step failures are folded in so they surface, not swallow.
try:
    from playwright.sync_api import Error as _PWError
    _PW_ERRS: tuple = (_PWError, PWTimeout)
except ImportError:  # pragma: no cover
    _PW_ERRS = (PWTimeout,)
_F6_ERRS: tuple = (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) + _PW_ERRS


def _dismiss(page) -> None:
    page.evaluate(
        """() => {
      try {
        localStorage.setItem('aurion_onboard_step', 'done');
        localStorage.setItem('aurion.spotlight.done', '1');
        localStorage.setItem('aurion.entry_done', '1');
      } catch(_e) {}
      for (const sel of [
        '[data-testid="entry-skip"]','[data-testid="spawn-submit"]',
        '[data-testid="onboard-skip"]','[data-testid="spotlight-skip"]',
        '[data-testid="session-expired-restart"]'
      ]) {
        const b = document.querySelector(sel);
        if (b) try { b.click(); } catch(_e) {}
      }
      const ov = document.getElementById('onboardOverlay');
      if (ov) { ov.style.display = 'none'; ov.classList.remove('onboard-on'); }
      const vm = document.getElementById('victoryMoment');
      if (vm) { vm.style.display = 'none'; document.body.classList.remove('victory-active'); }
    }"""
    )


def _flow(page) -> Dict[str, Any]:
    return page.evaluate(
        """() => {
      const st = (window.S && S.status) || {};
      const pf = st.player_flow || {};
      const acts = pf.available_actions || [];
      const prim = acts.find(a => a && a.primary) || acts[0] || null;
      return {
        phase: pf.phase || null,
        goal_id: (pf.current_goal && pf.current_goal.id) || null,
        goal_label: (pf.current_goal && pf.current_goal.label) || null,
        primary_id: prim && prim.id || null,
        primary_api: prim && prim.api || null,
        militia: Math.floor(((st.troops||{}).militia)||0),
        barracks: Math.floor(((((st.village||{}).buildings)||{}).barracks)||0),
        farm: Math.floor(((((st.village||{}).buildings)||{}).farm)||0)
             || Math.floor(((((st.village||{}).buildings)||{}).crop_field)||0),
        first_combat: !!(pf.quest_rail && pf.quest_rail.first_combat_done),
        keys: Number(st.dungeon_keys || 0),
        village_id: st.village_id || (st.village && st.village.id) || null,
        studio_display: (() => {
          const el = document.getElementById('studioCta');
          if (!el) return 'missing';
          return (el.style.display || getComputedStyle(el).display || '');
        })(),
        body_text: (document.body && document.body.innerText || '').slice(0, 12000),
      };
    }"""
    )


def _click_primary(page) -> str:
    """Click dungeon/attack confirm, expedition choice, or taskmaster primary (art7 style)."""
    try:
        return page.evaluate(
            """() => {
          const replayClose = document.querySelector('[data-testid="replay-close"]');
          if (replayClose) { replayClose.click(); return 'replay-close'; }
          for (const sel of ['[data-testid="dungeon-modal-confirm"]',
                             '[data-testid="attack-modal-confirm"]',
                             '[data-testid="victory-claim-reward"]']) {
            const confirm = document.querySelector(sel);
            if (confirm && !confirm.disabled) { confirm.click(); return sel; }
          }
          const choices = document.querySelectorAll(
            '[data-testid^="expedition-choice"], #expeditionModalOverlay button.btn'
          );
          for (const b of choices) {
            if (b && !b.disabled && b.offsetParent !== null) { b.click(); return 'expedition_choice'; }
          }
          for (const sel of [
            '[data-testid="taskmaster-cta"]:not([disabled])',
            '[data-testid="taskmaster-claim-link"]',
            '[data-testid="attention-primary-cta"]',
            '[data-testid="next-action-chip"]',
            '#attentionRailBody button.gold',
            'button.btn.gold'
          ]) {
            const b = document.querySelector(sel);
            if (b && !b.disabled && b.offsetParent !== null) {
              b.click();
              return sel;
            }
          }
          return '';
        }"""
        ) or ""
    except _F6_ERRS as e:
        sys.stderr.write(f"[f6] click_primary eval failed: {e}\n")
        return ""


def _set_locale(page, lang: str) -> None:
    page.evaluate(
        """(lang) => {
      try { localStorage.setItem('aurion.locale', lang); } catch(_e) {}
      const btns = document.querySelectorAll('#localeSwitch button, [data-locale]');
      for (const b of btns) {
        const v = (b.getAttribute('data-locale') || b.dataset.locale || b.textContent || '').toLowerCase();
        if (v.includes(lang)) { b.click(); return; }
      }
      if (typeof setLocale === 'function') setLocale(lang);
      if (typeof switchLocale === 'function') switchLocale(lang);
    }""",
        lang,
    )
    page.wait_for_timeout(400)


def _honesty(snap: Dict[str, Any]) -> Dict[str, bool]:
    text = str(snap.get("body_text") or "")
    return {
        "no_raw_no_village_sentence": "No village found at specified coordinates" not in text,
        "no_tutorial_keyrun_leak": "tutorial_keyrun" not in text,
        "studio_cta_hidden": str(snap.get("studio_display") or "") in ("none", "missing"),
        "no_guest_id_chrome": not bool(re.search(r"\bguest_\d+\b", text)),
    }


def _walk_locale(page, locale: str, max_clicks: int = 120) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "locale": locale,
        "articles": {},
        "honesty": {},
        "clicks": [],
        "ok": False,
        "notes": [],
    }
    page.goto(f"{BASE}/play.html?fresh=1", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(1500)
    _dismiss(page)
    _set_locale(page, locale)
    page.wait_for_timeout(800)
    _dismiss(page)

    # Try entry submit if still visible
    for sel in (
        '[data-testid="entry-submit"]',
        '[data-testid="spawn-submit"]',
        '[data-testid="entry-continue"]',
        'button.btn.gold',
    ):
        try:
            loc = page.locator(sel).first
            if loc.count() and loc.is_visible():
                loc.click(timeout=2000)
                page.wait_for_timeout(800)
                break
        except _F6_ERRS as e:
            sys.stderr.write(f"[f6] spawn/entry click {sel!r} failed: {e}\n")
    _dismiss(page)
    page.wait_for_timeout(1200)

    seen_phases: List[str] = []
    for i in range(max_clicks):
        snap = _flow(page)
        phase = str(snap.get("phase") or "")
        if phase and (not seen_phases or seen_phases[-1] != phase):
            seen_phases.append(phase)

        # Article markers
        if snap.get("village_id") and "1_entry" not in result["articles"]:
            result["articles"]["1_entry"] = {
                "pass": True,
                "detail": f"village={snap.get('village_id')}",
            }
        if snap.get("farm", 0) >= 1 and snap.get("barracks", 0) < 1:
            gid = str(snap.get("goal_id") or "")
            pid = str(snap.get("primary_id") or "")
            # Quest overlay may keep goal id as t2_build_barracks while primary is build_barracks.
            ok = ("barracks" in gid) and (pid == "build_barracks" or "barracks" in pid)
            result["articles"]["2_village_barracks_cta"] = {
                "pass": ok,
                "detail": f"goal={gid} primary={pid}",
            }
        if snap.get("barracks", 0) >= 1 and snap.get("militia", 0) == 0:
            pid = str(snap.get("primary_id") or "")
            result["articles"]["3_train"] = {
                "pass": pid.startswith("train_") or "train" in pid,
                "detail": f"primary={pid}",
            }
        if snap.get("militia", 0) >= 1 and (
            str(snap.get("primary_id") or "").startswith("target_")
            or "scout" in str(snap.get("primary_id") or "")
            or phase in ("ready_to_raid", "first_scout", "training_army")
        ):
            result["articles"].setdefault(
                "4_scout_ready",
                {"pass": True, "detail": f"phase={phase} primary={snap.get('primary_id')}"},
            )
        if snap.get("first_combat"):
            result["articles"]["5_raid"] = {"pass": True, "detail": "first_combat_done"}
        if int(snap.get("keys") or 0) > 0:
            result["articles"]["6_expedition_key"] = {
                "pass": True,
                "detail": f"keys={snap.get('keys')}",
            }
        if "dungeon" in phase or str(snap.get("primary_id") or "").startswith("dungeon_"):
            result["articles"].setdefault(
                "7_dungeon_cta",
                {"pass": True, "detail": f"phase={phase} primary={snap.get('primary_id')}"},
            )

        clicked = _click_primary(page)
        result["clicks"].append({"i": i, "phase": phase, "click": clicked, "goal": snap.get("goal_id")})
        if not clicked:
            # Try map / army tab to unblock
            for tab in ("map", "army", "village"):
                try:
                    page.evaluate(f"() => {{ if (typeof switchTab==='function') switchTab('{tab}'); }}")
                    page.wait_for_timeout(400)
                except _F6_ERRS as e:
                    sys.stderr.write(f"[f6] switchTab({tab}) failed: {e}\n")
            clicked2 = _click_primary(page)
            result["clicks"][-1]["retry"] = clicked2
            if not clicked2:
                break
        page.wait_for_timeout(1400)
        _dismiss(page)

        # Stop early if we have first combat + key (core of 1-6)
        if snap.get("first_combat") and int(snap.get("keys") or 0) > 0 and i > 40:
            break

    final = _flow(page)
    result["honesty"] = _honesty(final)
    result["final"] = {
        "phase": final.get("phase"),
        "goal_id": final.get("goal_id"),
        "primary_id": final.get("primary_id"),
        "militia": final.get("militia"),
        "barracks": final.get("barracks"),
        "farm": final.get("farm"),
        "keys": final.get("keys"),
        "first_combat": final.get("first_combat"),
        "village_id": final.get("village_id"),
        "phases_seen": seen_phases,
    }

    # Minimum acceptance for automated stand-in: entry + barracks CTA honesty + studio hidden
    arts = result["articles"]
    must = [
        arts.get("1_entry", {}).get("pass"),
        all(result["honesty"].values()),
    ]
    # If we reached farm-without-barracks, barracks CTA must have passed
    if "2_village_barracks_cta" in arts:
        must.append(arts["2_village_barracks_cta"].get("pass"))
    result["ok"] = all(bool(x) for x in must) and bool(arts.get("1_entry", {}).get("pass"))
    if not arts.get("5_raid"):
        result["notes"].append("raid/first_combat not reached in click budget — continue manually")
    if not arts.get("6_expedition_key"):
        result["notes"].append("expedition key not reached in click budget — continue manually")
    if not arts.get("7_dungeon_cta"):
        result["notes"].append("dungeon CTA not reached in click budget — continue manually")
    return result


def main() -> int:
    report: Dict[str, Any] = {
        "schema": "human_acceptance_f6_result_v1",
        "base": BASE,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "locales": {},
    }
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        try:
            for loc in ("en", "cs"):
                print(f"[F6] walking locale={loc} …")
                report["locales"][loc] = _walk_locale(page, loc)
                print(
                    f"[F6] {loc}: ok={report['locales'][loc]['ok']} "
                    f"articles={list(report['locales'][loc]['articles'].keys())} "
                    f"honesty={report['locales'][loc]['honesty']}"
                )
        finally:
            browser.close()

    report["ended_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    report["verdict"] = (
        "F6_AUTO_PASS"
        if all(v.get("ok") for v in report["locales"].values())
        else "F6_AUTO_PARTIAL"
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(f"[F6] wrote {OUT}")
    print(f"[F6] verdict={report['verdict']}")
    return 0 if report["verdict"] == "F6_AUTO_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
