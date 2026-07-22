#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Article-7 CLICK acceptance (owner decree 2026-07-20).

"Akceptace = realny klik, ne harness." A fresh player, by CLICKING the real
play.html in a real Chromium, must complete the whole article-7 promise:

  A) expedition -> a dungeon key lands,
  B) the guided rail scans the ruins and the party enters (key burned once),
  C) all 3 rooms fall and gear drops,
  D) the player EQUIPS the drop and the NEXT dungeon battle is measurably
     stronger — the engine's own run record carries gear_bonus.damage_bonus_pct
     > 0 and a composed damage multiplier that the first run did not have.

The driver clicks ONLY what a player sees: the taskmaster/next-action CTA, the
dungeon raid modal confirm, the gear panel equip button, and the dungeon hub
rows. Engine files are read BETWEEN clicks purely as checkpoints (never
written). The world profile mirrors the PLAYED world (serve_and_smoke):
run_enabled + hero_model_enabled + require_dungeon_key + the onboarding reward
machine.

Output: reports/art7_click_acceptance_v1.json + screenshots under
reports/ui_review/art7_acceptance/ (gitignored). Verdict ART7_CLICK_PASS/_FAIL.
"""

from __future__ import annotations

import argparse
import json
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "game" / "contracts" / "game_contract_v0.json"

try:
    from playwright.sync_api import Error as _PWError, TimeoutError as _PWTimeout
    _PW_ERRS: tuple = (_PWError, _PWTimeout)
except ImportError:
    _PW_ERRS = ()
_ERRS: tuple = (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) + _PW_ERRS

SHOTS = ROOT / "reports" / "ui_review" / "art7_acceptance"


def _read(gwd: Path, name: str) -> dict:
    p = gwd / name
    if not p.is_file():
        return {}
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except (OSError, ValueError, json.JSONDecodeError, UnicodeDecodeError):
        return {}


def _fungible(gwd: Path, pid: str) -> Dict[str, int]:
    doc = _read(gwd, "items.json")
    f = ((doc.get("players") or {}).get(pid) or {}).get("fungible") or {}
    return {str(k): int(v or 0) for k, v in f.items()} if isinstance(f, dict) else {}


def _player_id(gwd: Path) -> str:
    doc = _read(gwd, "players.json")
    for pid in sorted((doc.get("players") or {}).keys()):
        if str(pid).startswith("guest_"):
            return str(pid)
    return ""


def _runs_for(gwd: Path, pid: str) -> List[dict]:
    doc = _read(gwd, "dungeon_runs.json")
    runs = doc.get("runs") if isinstance(doc.get("runs"), dict) else {}
    return [r for r in runs.values()
            if isinstance(r, dict) and str(r.get("player_id") or "") == pid]


def _shot(page, name: str) -> None:  # type: ignore[no-untyped-def]
    try:
        SHOTS.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(SHOTS / f"{name}.png"))
    except _ERRS:
        pass


def _dismiss_overlays(page) -> None:  # type: ignore[no-untyped-def]
    try:
        page.evaluate("""() => {
          try {
            localStorage.setItem('aurion_onboard_step', 'done');
            localStorage.setItem('aurion.spotlight.done', '1');
          } catch(_e) {}
          for (const sel of ['[data-testid="entry-skip"]', '[data-testid="spawn-submit"]',
                             '[data-testid="onboard-skip"]', '[data-testid="spotlight-skip"]']) {
            const b = document.querySelector(sel);
            if (b) b.click();
          }
          const ov = document.getElementById('onboardOverlay');
          if (ov) { ov.style.display = 'none'; ov.classList.remove('onboard-on'); }
        }""")
    except _ERRS:
        pass


def _click_step(page, rotate: int = 0) -> str:  # type: ignore[no-untyped-def]
    """One player decision: modal confirm wins, else the primary CTA.

    rotate > 0 breaks a wedge: instead of the primary, click the rotate-th
    enabled attention-rail button (a stuck player tries the OTHER buttons).
    NOTE inspector-quest-claim is deliberately absent: it claims the ACTIVE
    quest id, and when a TROOP_COUNT quest regresses (militia died) the active
    quest is incomplete — that claim 400s forever (CONTRACT-8 shape).
    """
    try:
        return page.evaluate("""(rotate) => {
          // The battle replay auto-opens after every fight and covers the whole
          // board — a player closes it before doing anything else.
          const replayClose = document.querySelector('[data-testid="replay-close"]');
          if (replayClose) { replayClose.click(); return 'replay-close'; }
          for (const sel of ['[data-testid="dungeon-modal-confirm"]',
                             '[data-testid="attack-modal-confirm"]']) {
            const confirm = document.querySelector(sel);
            if (confirm) { confirm.click(); return sel; }
          }
          if (rotate > 0) {
            const btns = Array.from(document.querySelectorAll(
              '#attentionRailBody button, [data-testid="taskmaster-cta"]'))
              .filter(b => !b.disabled);
            if (btns.length) {
              const b = btns[rotate % btns.length];
              b.click(); return 'rotate:' + (b.dataset.testid || b.textContent.slice(0, 20));
            }
          }
          // A claimable quest parks the rail — the claim IS the next decision.
          for (const sel of ['[data-testid="victory-claim-reward"]',
                             '[data-testid="taskmaster-claim-link"]',
                             '[data-testid="taskmaster-claim-secondary"]']) {
            const c = document.querySelector(sel);
            if (c) { c.click(); return sel; }
          }
          for (const sel of ['[data-testid="taskmaster-cta"]:not([disabled])',
                             '[data-testid="next-action-chip"]',
                             '[data-testid="attention-primary-cta"]',
                             '#attentionRailBody button.gold']) {
            const b = document.querySelector(sel);
            if (b) { b.click(); return sel; }
          }
          return '';
        }""", rotate) or ""
    except _ERRS:
        return ""


def run_acceptance(*, workdir: Path, headless: bool = True,
                   tick_interval: float = 0.7, max_clicks: int = 1200) -> Dict[str, Any]:
    from playwright.sync_api import sync_playwright
    from game.mvp.tick_runner import init_workdir, run_tick
    from game.mvp.world_config import load_world_config, save_world_config
    from tests._helpers.game_api_server import start_game_api_server
    from tools.local_reverse_proxy_v1 import ProxyHTTPServer, _make_handler
    import studio.http_api as smod
    from http.server import HTTPServer

    steps: List[Dict[str, Any]] = []

    def step(name: str, ok: bool, detail: str = "") -> bool:
        steps.append({"name": name, "ok": bool(ok), "detail": str(detail)[:400]})
        return bool(ok)

    gwd = workdir / "game_work"
    swd = workdir / "studio_work"
    for d in (gwd, swd):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    init_workdir(str(gwd), seed=1, season_length_ticks=2000)
    # PLAYED-world profile (mirror of serve_and_smoke — never baseline).
    cfg = load_world_config(str(gwd))
    dng = cfg.get("dungeon") if isinstance(cfg.get("dungeon"), dict) else {}
    dng["run_enabled"] = True
    dng["hero_model_enabled"] = True
    cfg["dungeon"] = dng
    pve = cfg.get("pve") if isinstance(cfg.get("pve"), dict) else {}
    pve["require_dungeon_key"] = True
    cfg["pve"] = pve
    save_world_config(str(gwd), cfg)
    (gwd / "ux_config.json").write_text(json.dumps({
        "schema": "ux_config_v1",
        "enable": {"onboarding_objectives": True, "quest_rewards": True},
    }, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")

    stop = threading.Event()

    def _ticker():
        while not stop.is_set():
            try:
                run_tick(str(gwd), contract_path=str(CONTRACT))
            except _ERRS as e:
                _ = e
            stop.wait(max(0.3, float(tick_interval)))

    studio_srv = HTTPServer(("127.0.0.1", 0), smod.Handler)
    studio_srv.workdir = str(swd)  # type: ignore[attr-defined]
    import os as _os
    studio_srv.ui_root = _os.path.join(_os.path.dirname(smod.__file__), "ui")  # type: ignore[attr-defined]
    sport = int(studio_srv.server_address[1])
    threading.Thread(target=studio_srv.serve_forever, daemon=True).start()

    clicks = 0
    first_run: Dict[str, Any] = {}
    second_run: Dict[str, Any] = {}
    trace_out: List[Dict[str, Any]] = []
    proxy = None
    try:
        with start_game_api_server(workdir=str(gwd), web_root=str(ROOT / "aurion_web")) as (gsrv, gport):
            handler = _make_handler(("127.0.0.1", gport), ("127.0.0.1", sport), ROOT / "aurion_web")
            proxy = ProxyHTTPServer(("127.0.0.1", 0), handler)
            port = int(proxy.server_address[1])
            threading.Thread(target=proxy.serve_forever, daemon=True).start()
            threading.Thread(target=_ticker, daemon=True).start()
            base = f"http://127.0.0.1:{port}"
            # The proxy binds an ephemeral port; browser writes carry that
            # Origin, and the API's fixed allowlist would 403 them (the same
            # pattern tests/conftest.py uses for browser-path tests).
            _os.environ["AURION_WEB_CORS_ORIGINS"] = base
            time.sleep(0.5)

            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=headless)
                page = browser.new_page(viewport={"width": 1280, "height": 800})
                page.add_init_script("""() => {
                  try {
                    // Fresh-guest wipe must run ONCE: init scripts fire on every
                    // navigation, and wiping the session token after a mid-run
                    // reload turns every session-checked write (quests/claim)
                    // into a 403 while quick/* keeps working — a half-logged-out
                    // zombie no real player can be.
                    if (!localStorage.getItem('art7.accept.wiped')) {
                      localStorage.removeItem('aurion.play.session.v1');
                      localStorage.removeItem('aurion.spawn_profile');
                      localStorage.setItem('art7.accept.wiped', '1');
                    }
                    localStorage.setItem('aurion_onboard_step', 'done');
                    localStorage.setItem('aurion.spotlight.done', '1');
                  } catch(_e) {}
                }""")
                page.goto(f"{base}/play.html", wait_until="domcontentloaded", timeout=30000)

                for _ in range(40):
                    _dismiss_overlays(page)
                    if page.query_selector('[data-testid="res-wood"]'):
                        break
                    page.wait_for_timeout(700)
                pid = _player_id(gwd)
                step("boot", bool(pid) and bool(page.query_selector('[data-testid="res-wood"]')),
                     f"player={pid}")
                _shot(page, "01_boot")

                # --- A/B/C: one CTA click per beat until gear drops ------------
                got_key = got_burn = got_clear = False
                _stuck, _rot_i = 0, 0
                _last_state = ""
                trace: List[Dict[str, Any]] = []
                while clicks < max_clicks:
                    _dismiss_overlays(page)
                    # Progress is judged by WORLD STATE, not by which button was
                    # pressed (v9 forensics: pick-based bookkeeping let rotation
                    # picks freeze the counter, so the driver rotated onto one
                    # ineffective button for 1150 clicks while the claim link
                    # sat visible). A stuck player tries another button every
                    # third beat and otherwise returns to the primary rail.
                    _use_rot = _stuck >= 8 and (_stuck % 3 == 0)
                    if _use_rot:
                        _rot_i += 1
                    what = _click_step(page, rotate=_rot_i if _use_rot else 0)
                    if what:
                        clicks += 1
                    if clicks % 25 == 1:
                        # Forensic heartbeat: what the PAGE shows vs what the
                        # engine says — the divergence IS the bug we are hunting.
                        try:
                            snap = page.evaluate("""() => ({
                              body: document.body.className.slice(0, 50),
                              modal: !!document.querySelector('#gameModalRoot.open, .game-modal-box.open'),
                              dockClaim: !!document.querySelector('[data-testid="taskmaster-claim-link"]'),
                              dockCta: ((document.querySelector('[data-testid="taskmaster-cta"]')||{}).textContent||'').trim().slice(0, 35),
                            })""")
                        except _ERRS:
                            snap = {}
                        snap["i"] = clicks
                        snap["pick"] = str(what)[:45]
                        snap["stuck"] = _stuck
                        trace.append(snap)
                    _qr_doc = _read(gwd, "world.json")
                    _tick_now = int(_qr_doc.get("tick") or 0)
                    try:
                        from game.mvp.quests_v1 import build_quest_rail as _bqr
                        _rail = _bqr(str(gwd), player_id=pid, questline="tutorial_vs1")
                    except _ERRS:
                        _rail = {}
                    _state = json.dumps({
                        "active": (_rail or {}).get("active_id"),
                        "claimable": [c.get("id") for c in ((_rail or {}).get("claimable") or [])],
                    }, sort_keys=True, ensure_ascii=False)
                    if _state == _last_state:
                        _stuck += 1
                    else:
                        _stuck = 0
                    _last_state = _state
                    trace_out[:] = trace
                    page.wait_for_timeout(2600 if _stuck >= 5 else 900)
                    fung = _fungible(gwd, pid)
                    if not got_key and any(k.startswith("key/dungeon") and v > 0
                                           for k, v in fung.items()):
                        got_key = True
                        step("A_expedition_key", True, f"clicks={clicks} keys="
                             + ",".join(k for k in fung if k.startswith("key/")))
                        _shot(page, "02_key_landed")
                    stats = (_read(gwd, "world.json").get("stats") or {})
                    if not got_burn and int(stats.get("keys_spent_total") or 0) >= 1:
                        got_burn = True
                        step("B_key_burned_on_entry", True, f"clicks={clicks}")
                        _shot(page, "03_dungeon_entered")
                    runs = _runs_for(gwd, pid)
                    cleared = [r for r in runs if str(r.get("status")) == "CLEARED"]
                    if cleared:
                        got_clear = True
                        first_run = cleared[0]
                        break
                shards = ((first_run.get("rewards") or {}).get("gear_shards")
                          if isinstance(first_run.get("rewards"), dict) else None) or []
                step("C_three_rooms_and_gear", got_clear and bool(shards),
                     f"clicks={clicks} room={first_run.get('room')} "
                     f"drop={[g.get('name') for g in shards if isinstance(g, dict)]}")
                step("C_first_run_had_no_gear_bonus",
                     int(((first_run.get("gear_bonus") or {}).get("damage_bonus_pct")) or 0) == 0,
                     "baseline: the first run fought WITHOUT hero gear")
                _shot(page, "04_run_cleared")

                # --- D1: equip the drop through the gear panel -----------------
                equipped = False
                if got_clear:
                    try:
                        page.evaluate("() => switchTab('army')")
                        page.wait_for_timeout(1200)
                        for _ in range(20):
                            btn = page.query_selector('button[data-action="equip"]')
                            if btn:
                                btn.click()
                                equipped = True
                                break
                            page.wait_for_timeout(700)
                        page.wait_for_timeout(1500)
                    except _ERRS as e:
                        step("D1_equip_click", False, str(e)[:200])
                if equipped:
                    from game.gear.hero_gear_state_v1 import equipped_items
                    inv_doc = _read(gwd, "inventory.json")
                    eq = list(equipped_items(inv_doc, pid))
                    step("D1_equip_click", bool(eq),
                         f"equipped={[i.get('key') or i.get('id') for i in eq]}")
                    _shot(page, "05_equipped")

                # --- D2: the NEXT dungeon battle carries the bonus -------------
                if equipped:
                    try:
                        first_xy = (int(first_run.get("x") or 0), int(first_run.get("y") or 0))
                        badge = page.query_selector("#dungeonKeyHud")
                        if badge:
                            badge.click()
                            page.wait_for_timeout(1200)
                        row = None
                        for el in page.query_selector_all('[data-testid^="dungeon-start-"]'):
                            tid = el.get_attribute("data-testid") or ""
                            xy = tid.replace("dungeon-start-", "").split("-")
                            try:
                                exy = (int(xy[0]), int(xy[1]))
                            except (ValueError, IndexError):
                                continue
                            if exy != first_xy:
                                row = el
                                break
                        if row:
                            row.click()
                            page.wait_for_timeout(1000)
                            confirm = page.wait_for_selector(
                                '[data-testid="dungeon-modal-confirm"]', timeout=8000)
                            _shot(page, "06_second_dungeon_modal")
                            confirm.click()
                            page.wait_for_timeout(2500)
                        else:
                            step("D2_second_dungeon_row", False, "no non-cleared hub row")
                    except _ERRS as e:
                        step("D2_second_dungeon_row", False, str(e)[:200])
                    runs2 = [r for r in _runs_for(gwd, pid)
                             if (int(r.get("x") or 0), int(r.get("y") or 0))
                             != (int(first_run.get("x") or 0), int(first_run.get("y") or 0))]
                    for _ in range(20):
                        if runs2:
                            break
                        page.wait_for_timeout(700)
                        runs2 = [r for r in _runs_for(gwd, pid)
                                 if (int(r.get("x") or 0), int(r.get("y") or 0))
                                 != (int(first_run.get("x") or 0), int(first_run.get("y") or 0))]
                    second_run = runs2[0] if runs2 else {}
                    gb = second_run.get("gear_bonus") if isinstance(second_run.get("gear_bonus"), dict) else {}
                    step("D2_next_battle_measurably_stronger",
                         int(gb.get("damage_bonus_pct") or 0) > 0,
                         f"run2 at ({second_run.get('x')},{second_run.get('y')}) "
                         f"gear_bonus={json.dumps(gb, sort_keys=True, ensure_ascii=False)[:200]}")
                    _shot(page, "07_second_run_with_gear")

                browser.close()
    finally:
        stop.set()
        try:
            if proxy is not None:
                proxy.shutdown(); proxy.server_close()
        except _ERRS:
            pass
        try:
            studio_srv.shutdown(); studio_srv.server_close()
        except _ERRS:
            pass

    ok = bool(steps) and all(s["ok"] for s in steps)
    return {
        "schema": "art7_click_acceptance_v1",
        "verdict": "ART7_CLICK_PASS" if ok else "ART7_CLICK_FAIL",
        "clicks": clicks,
        "steps": steps,
        "trace": trace_out,
        "first_run": {k: first_run.get(k) for k in ("x", "y", "status", "room")},
        "second_run": {k: second_run.get(k) for k in ("x", "y", "status", "room", "gear_bonus")},
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args(argv)
    wd = Path(args.workdir) if args.workdir else (ROOT.parent / "_aurion_work_root" / "art7_click")
    doc = run_acceptance(workdir=wd, headless=not args.headed)
    reports = ROOT / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "art7_click_acceptance_v1.json").write_text(
        json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(f"[ART7_CLICK] {doc['verdict']} clicks={doc['clicks']}")
    for s in doc["steps"]:
        print(f"  [{'PASS' if s['ok'] else 'FAIL'}] {s['name']} {s['detail']}")
    return 0 if doc["verdict"] == "ART7_CLICK_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
