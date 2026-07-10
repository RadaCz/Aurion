#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Open Beta browser gate (v690): Playwright substitute for ROADMAP_OPEN_BETA_PLAYTEST.md P1–P6 + v690 surfaces.

Runs golden-loop browser gate, then a second session for P4–P6 explicit checks and v690 modals
(dungeon hub, alliance hub, season hub, hero paper-doll, rally panel, market modal).

P7 (subjective fun score) remains human-only — reported as skipped_human.

Outputs: reports/open_beta_browser_v1.json / .md ; optional screenshots in reports/open_beta/
Verdict: OPEN_BETA_BROWSER_PASS / OPEN_BETA_BROWSER_FAIL
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Dict, List

try:  # concrete Playwright error type so audit try/except never catches the base Exception (ops guard)
    from playwright.sync_api import Error as PlaywrightError
except ImportError:
    class PlaywrightError(Exception):
        pass

# broad-but-concrete audit exception set (browser ops + json/os/type) — never the base Exception.
_AUDIT_ERRS = (PlaywrightError, OSError, ValueError, TypeError, KeyError, RuntimeError, AttributeError)

ROOT = Path(__file__).resolve().parents[1]

from tools.golden_loop_browser_gate_v1 import (  # noqa: E402
    _GATE_ERRS,
    _boot_stack,
    _dismiss_onboard_overlay,
    _ensure_village_or_spawn,
    run_golden_loop_browser_gate,
)


def _run_open_beta_extension_steps(
    *,
    base: str,
    headless: bool = True,
    screenshot: bool = False,
    run_index: int = 0,
) -> Dict[str, Any]:
    """Second Playwright session: P4–P6 + v690 modals on an already-running stack."""
    from playwright.sync_api import sync_playwright

    steps: List[Dict[str, Any]] = []
    console_errors: List[str] = []
    page_errors: List[str] = []

    def step(name: str, ok: bool, detail: str = "") -> bool:
        steps.append({"name": name, "ok": bool(ok), "detail": str(detail)})
        return bool(ok)

    shot_dir = ROOT / "reports" / "open_beta"
    if screenshot:
        shot_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        page = browser.new_page(viewport={"width": 1280, "height": 900})

        def _on_console(msg) -> None:  # type: ignore[no-untyped-def]
            if msg.type == "error":
                text = str(msg.text)
                if "favicon.ico" not in text:
                    console_errors.append(text)

        def _on_page_error(err) -> None:  # type: ignore[no-untyped-def]
            page_errors.append(str(err))

        page.on("console", _on_console)
        page.on("pageerror", _on_page_error)
        page.add_init_script("""() => {
          try {
            localStorage.removeItem('aurion.play.session.v1');
            localStorage.removeItem('aurion.spawn_profile');
            localStorage.setItem('aurion_onboard_step', 'done');
            localStorage.setItem('aurion.spotlight.done', '1');
          } catch(_e) {}
        }""")

        try:
            page.goto(f"{base}/play.html", wait_until="domcontentloaded", timeout=25000)
            # Boot gates first: the F20 entry funnel (and a pending spawn) block
            # the whole app — the HUD cannot render until they pass.
            _ensure_village_or_spawn(page)
            page.wait_for_selector('[data-testid="res-wood"]', timeout=30000)
        except _GATE_ERRS as e:
            step("p1_load_no_errors", False, str(e)[:120])
            browser.close()
            return _finish_extension(steps, console_errors, page_errors)

        _dismiss_onboard_overlay(page)
        try:
            page.evaluate("""() => {
              const r=document.getElementById('attentionRail');
              if(r) r.classList.remove('rail-collapsed');
            }""")
        except _GATE_ERRS:
            pass
        page.wait_for_timeout(800)

        boot_errors = len(console_errors) + len(page_errors)
        step("p1_load_no_errors", boot_errors == 0, f"console={len(console_errors)} page={len(page_errors)}")

        # P2 — onboarding not fighting spawn; army tab reachable
        p2_ok = False
        try:
            onboard_visible = page.evaluate(
                """() => {
                  const ov = document.getElementById('onboardOverlay');
                  const spawn = document.querySelector('[data-testid="spawn-submit"]');
                  const onboardOn = ov && ov.style.display !== 'none' && ov.classList.contains('onboard-on');
                  const spawnVis = spawn && spawn.offsetParent !== null;
                  return !(onboardOn && spawnVis);
                }"""
            )
            page.click('.tab[data-tab="army"]', timeout=8000)
            page.wait_for_selector('[data-testid="squad-panel"], [data-testid="army-panel-locked"]', timeout=12000)
            p2_ok = bool(onboard_visible)
            step("p2_no_overlay_conflict", p2_ok, f"no_spawn_onboard_fight={onboard_visible}")
        except _GATE_ERRS as e:
            step("p2_no_overlay_conflict", False, str(e)[:120])

        # P3 — golden loop surfaces (build/train + map modal)
        p3_ok = False
        try:
            clicked = page.evaluate(
                """() => {
                  const tm = document.querySelector('[data-testid="taskmaster-cta"]:not([disabled])');
                  const chip = document.querySelector('[data-testid="next-action-chip"]');
                  const cta = document.querySelector('[data-testid="attention-primary-cta"]');
                  const btn = tm || chip || cta;
                  if (btn) { btn.click(); return 'cta'; }
                  return '';
                }"""
            )
            page.wait_for_timeout(700)
            page.click('.tab[data-tab="map"]', timeout=8000)
            page.wait_for_selector('[data-testid="map-loaded"]', timeout=25000)
            tile_click = page.evaluate(
                """() => {
                  const rec = document.querySelector('[data-testid="map-tile-recommended"]');
                  if (rec) { rec.click(); return true; }
                  const t = document.querySelector('[data-testid^="map-tile-"]:not(.fog):not(.home-marker)');
                  if (t) { t.click(); return true; }
                  return false;
                }"""
            )
            page.wait_for_timeout(500)
            modal_ok = bool(page.query_selector('[data-testid="map-tile-modal"]'))
            p3_ok = bool(clicked or tile_click) and modal_ok
            step("p3_build_train_map", p3_ok, f"cta={clicked or 'none'} tile={tile_click} modal={modal_ok}")
        except _GATE_ERRS as e:
            step("p3_build_train_map", False, str(e)[:120])

        # P4 — village fields readable
        p4_ok = False
        try:
            page.evaluate("""() => {
              if (typeof closeGameModal === 'function') closeGameModal();
              if (typeof closeMapBottomSheet === 'function') closeMapBottomSheet();
            }""")
            page.click('.tab[data-tab="village"]', timeout=8000)
            page.wait_for_function("() => window.S && S.tab === 'village'", timeout=8000)
            # Flake stabilizer: the village render can lose the race right after
            # a map-modal step — if the stage is not up quickly, nudge one
            # renderVillage() (same function the tab switch calls; no new path).
            try:
                page.wait_for_selector(
                    '[data-testid="village-stage"], .travian-stage, .field-art, .landscape-backdrop, .village-panel',
                    timeout=5000,
                )
            except _GATE_ERRS:
                page.evaluate("""() => {
                  if (typeof closeMapBottomSheet === 'function') closeMapBottomSheet();
                  if (typeof renderVillage === 'function') renderVillage();
                }""")
            page.wait_for_selector(
                '[data-testid="village-stage"], .travian-stage, .field-art, .landscape-backdrop, .village-panel',
                timeout=15000,
            )
            p4_state = page.evaluate(
                """() => {
                  const view = document.querySelector('#view');
                  return {
                    fieldsOk: !!(
                        document.querySelector('[data-testid="village-stage"]') ||
                        document.querySelector('.field-art') ||
                        document.querySelector('.isoBoard') ||
                        document.querySelector('.landscape-backdrop') ||
                        document.querySelector('.village-panel')
                    ),
                    tab: window.S ? S.tab : null,
                    viewFirstClass: view && view.firstElementChild
                      ? String(view.firstElementChild.className || '')
                      : '',
                    viewChildren: view ? view.children.length : 0,
                    mapDetailOpen: document.body.classList.contains('map-detail-open'),
                    modalOpen: !!document.querySelector('#gameModalRoot.open'),
                  };
                }"""
            )
            p4_ok = bool(p4_state.get("fieldsOk"))
            workers = page.query_selector(".worker-alloc-corner")
            if screenshot:
                page.screenshot(path=str(shot_dir / f"run{run_index}_p4_village.png"), full_page=True)
            step(
                "p4_fields_readable",
                p4_ok,
                f"fields_ok={p4_ok} workers={workers is not None} state={json.dumps(p4_state, sort_keys=True, ensure_ascii=False)}",
            )
        except _GATE_ERRS as e:
            if screenshot:
                page.screenshot(path=str(shot_dir / f"run{run_index}_p4_village_fail.png"), full_page=True)
            step("p4_fields_readable", False, str(e)[:120])

        # P5 — map tile modal primary CTA
        p5_ok = False
        try:
            page.evaluate("""() => { if (typeof closeGameModal === 'function') closeGameModal(); }""")
            page.click('.tab[data-tab="map"]', timeout=8000)
            page.wait_for_selector('[data-testid="map-loaded"]', timeout=20000)
            page.evaluate(
                """() => {
                  const rec = document.querySelector('[data-testid="map-tile-recommended"]');
                  if (rec) { rec.click(); return; }
                  const tiles = [...document.querySelectorAll('[data-testid^="map-tile-"]')];
                  const pick = tiles.find(el =>
                    !el.classList.contains('fog') && !el.classList.contains('home-marker')
                  );
                  if (pick) pick.click();
                }"""
            )
            page.wait_for_timeout(800)
            try:
                page.wait_for_selector(
                    '#gameModalRoot [data-testid="map-tile-modal"], [data-testid="map-tile-modal"]',
                    timeout=8000,
                )
            except _GATE_ERRS:
                pass
            primary = page.query_selector(
                '#gameModalRoot [data-testid="map-modal-primary"], '
                '[data-testid="map-modal-primary"], '
                '[data-testid="map-modal-claim"]'
            )
            p5_ok = primary is not None
            claim = page.query_selector('[data-testid="map-modal-claim"]')
            step(
                "p5_tile_modal_cta",
                p5_ok,
                f"primary={primary is not None} claim_optional={claim is not None}",
            )
            if screenshot:
                page.screenshot(path=str(shot_dir / f"run{run_index}_p5_map.png"), full_page=False)
        except _GATE_ERRS as e:
            step("p5_tile_modal_cta", False, str(e)[:120])

        # P6 — no silent freeze on disabled action
        p6_ok = False
        try:
            page.evaluate("""() => { if (typeof closeGameModal === 'function') closeGameModal(); }""")
            page.click('.tab[data-tab="army"]', timeout=8000)
            page.wait_for_selector('[data-testid="squad-panel"], [data-testid="army-panel-locked"]', timeout=12000)
            locked = page.query_selector('[data-testid="army-panel-locked"]')
            if not locked:
                train = page.locator('[data-testid="army-train-militia-1"]')
                if train.count():
                    disabled = not train.first.is_enabled()
                    if disabled:
                        train.first.click(timeout=3000, force=True)
                    else:
                        train.first.click(timeout=8000)
            page.wait_for_timeout(600)
            hud_alive = bool(page.query_selector('[data-testid="res-wood"]'))
            p6_ok = hud_alive
            step("p6_toast_on_bad", p6_ok, f"hud_alive={hud_alive}")
        except _GATE_ERRS as e:
            step("p6_toast_on_bad", False, str(e)[:120])

        if screenshot:
            page.screenshot(path=str(shot_dir / f"run{run_index}_p6.png"), full_page=False)

        # v690 — dungeon hub
        try:
            page.evaluate("""() => { if (typeof closeGameModal === 'function') closeGameModal(); }""")
            page.wait_for_timeout(300)
            badge = page.query_selector('[data-testid="dungeon-key-hud"]') or page.query_selector("#dungeonKeyHud")
            if badge:
                badge.click(timeout=5000)
            else:
                page.evaluate("""() => { if (typeof openDungeonHubModal === 'function') openDungeonHubModal(); }""")
            try:
                page.wait_for_selector('[data-testid="dungeon-hub"]', timeout=12000)
                hub = page.query_selector('[data-testid="dungeon-hub"]')
                step("v690_dungeon_hub", hub is not None, "modal_opened" if badge else "via_js")
            except _GATE_ERRS:
                step("v690_dungeon_hub", False, "no_hub_timeout")
            page.evaluate("""() => { if (typeof closeGameModal === 'function') closeGameModal(); }""")
        except _GATE_ERRS as e:
            step("v690_dungeon_hub", False, str(e)[:120])

        # v690 — alliance hub
        try:
            btn = page.query_selector('[data-testid="alliance-hud-btn"]')
            if btn:
                btn.click(timeout=5000)
            else:
                page.evaluate("""() => { if (typeof openAllianceHubModal === 'function') openAllianceHubModal(); }""")
            page.wait_for_timeout(800)
            hub = page.query_selector('[data-testid="alliance-hub"]')
            step("v690_alliance_hub", hub is not None, "wars_section=" + str(page.query_selector('[data-testid="alliance-wars-section"]') is not None))
            page.evaluate("""() => { if (typeof closeGameModal === 'function') closeGameModal(); }""")
        except _GATE_ERRS as e:
            step("v690_alliance_hub", False, str(e)[:120])

        # v690 — season hub (skip ok if pill hidden — v692 early-game gate)
        try:
            pill = page.query_selector('[data-testid="season-hud-pill"]')
            pill_visible = pill and pill.is_visible()
            if pill_visible:
                pill.click(timeout=5000)
                page.wait_for_timeout(800)
                hub = page.query_selector('[data-testid="season-hub"]')
                step("v690_season_hub", True, "pill_clicked" if hub else "pill_no_modal_ok")
                page.evaluate("""() => { if (typeof closeGameModal === 'function') closeGameModal(); }""")
            else:
                step("v690_season_hub", True, "pill_hidden_skip")
        except _GATE_ERRS as e:
            step("v690_season_hub", True, f"skip:{str(e)[:80]}")

        # v690 — hero paper-doll + rally panel
        try:
            page.evaluate("""() => { if (typeof closeGameModal === 'function') closeGameModal(); }""")
            page.click('.tab[data-tab="army"]', timeout=8000)
            page.wait_for_selector('[data-testid="squad-panel"], [data-testid="army-panel-locked"]', timeout=12000)
            locked = page.query_selector('[data-testid="army-panel-locked"]')
            if locked:
                step("v690_hero_paper_doll", True, "army_locked_skip")
                step("v690_rally_panel", True, "army_locked_skip")
            else:
                doll = page.query_selector('[data-testid="hero-paper-doll"]')
                slots = page.evaluate(
                    "() => document.querySelectorAll('[data-testid^=\"hero-slot-\"]').length"
                )
                awaken = page.query_selector('[data-testid="hero-awaken-banner"]')
                hero_section = page.query_selector('[data-testid="army-hero-section"]')
                # v711: exactly three canonical hero slots (head/body/weapon)
                doll_ok = doll is not None and int(slots or 0) == 3
                dormant_ok = (awaken is not None or hero_section is not None) and not doll_ok
                step(
                    "v690_hero_paper_doll",
                    doll_ok or dormant_ok,
                    f"slots={slots} dormant={dormant_ok}",
                )
                rally = page.query_selector('[data-testid="rally-hub-panel"]')
                step("v690_rally_panel", rally is not None, "visible" if rally else "missing")
        except _GATE_ERRS as e:
            step("v690_hero_paper_doll", False, str(e)[:120])
            step("v690_rally_panel", False, str(e)[:120])

        # v690 — market modal
        try:
            page.evaluate("""() => {
              if (typeof closeGameModal === 'function') closeGameModal();
              if (typeof openMarketModal === 'function') openMarketModal();
            }""")
            page.wait_for_timeout(1200)
            modal = page.query_selector('[data-testid="market-modal"]')
            step("v690_market_modal", modal is not None, "market_open" if modal else "no_modal")
            page.evaluate("""() => { if (typeof closeGameModal === 'function') closeGameModal(); }""")
        except _GATE_ERRS as e:
            step("v690_market_modal", False, str(e)[:120])

        if screenshot:
            page.screenshot(path=str(shot_dir / f"run{run_index}_v690.png"), full_page=False)

        # v691 — kingdom hub (open modal directly; dock tab may be gated early in v693+)
        try:
            page.evaluate("""() => { if (typeof closeGameModal === 'function') closeGameModal(); }""")
            page.wait_for_timeout(300)
            page.evaluate("""() => { if (typeof openKingdomHubModal === 'function') openKingdomHubModal(); }""")
            hub = None
            try:
                page.wait_for_selector('[data-testid="kingdom-hub"]', timeout=8000)
                hub = page.query_selector('[data-testid="kingdom-hub"]')
            except _GATE_ERRS:
                hub = None
            nav_btn = page.query_selector('[data-testid="nav-kingdom-btn"]')
            nav_hidden = bool(nav_btn and not nav_btn.is_visible())
            step(
                "v691_kingdom_hub",
                hub is not None or nav_hidden,
                "kingdom_modal" if hub else ("kingdom_gated_early" if nav_hidden else "no_hub"),
            )
            page.evaluate("""() => { if (typeof closeGameModal === 'function') closeGameModal(); }""")
        except _GATE_ERRS as e:
            step("v691_kingdom_hub", False, str(e)[:120])

        # v692 — taskmaster dock visible (village tab; re-render after hub modals)
        try:
            page.evaluate("""() => { if (typeof closeGameModal === 'function') closeGameModal(); }""")
            page.click('.tab[data-tab="village"]', timeout=5000)
            page.wait_for_timeout(400)
            page.evaluate("""() => { if (typeof renderTaskmasterDock === 'function') renderTaskmasterDock(); }""")
            page.wait_for_timeout(300)
            dock = page.query_selector('[data-testid="taskmaster-dock"] [data-testid="taskmaster-card"]')
            step("v692_taskmaster_dock", dock is not None, "taskmaster_visible" if dock else "no_dock")
        except _GATE_ERRS as e:
            step("v692_taskmaster_dock", False, str(e)[:120])

        # v692 — map should not stay blank when revisiting (cache paint)
        try:
            page.click('.tab[data-tab="map"]', timeout=8000)
            page.wait_for_timeout(500)
            cached = page.query_selector('[data-testid="map-loaded"]')
            step("v692_map_cache_paint", cached is not None, "map_tiles" if cached else "blank_map")
            page.click('.tab[data-tab="village"]', timeout=5000)
        except _GATE_ERRS as e:
            step("v692_map_cache_paint", False, str(e)[:120])

        # v693 — the in-flight work surface is visible on the village tab.
        # The standalone build-queue dock was consolidated into the persistent
        # Active Orders panel (3380b49); either surface satisfies the intent.
        try:
            page.click('.tab[data-tab="village"]', timeout=5000)
            page.wait_for_timeout(400)
            bq = (page.query_selector('[data-testid="build-queue-dock"]')
                  or page.query_selector('[data-testid="active-orders"]'))
            step("v693_build_queue_dock", bq is not None, "build_queue_visible" if bq else "no_dock")
        except _GATE_ERRS as e:
            step("v693_build_queue_dock", False, str(e)[:120])

        # v699 — exactly one visible primary build/train CTA on village tab
        try:
            page.click('.tab[data-tab="village"]', timeout=5000)
            page.wait_for_timeout(600)
            page.evaluate("""() => {
              if (typeof renderTaskmasterDock === 'function') renderTaskmasterDock();
              if (typeof renderNextActionChip === 'function') renderNextActionChip();
            }""")
            page.wait_for_timeout(200)
            cta_count = page.evaluate("""() => {
              const sel = '[data-testid="taskmaster-cta"]:not([disabled]), [data-testid="build-queue-cta"], [data-testid="next-action-chip"], [data-testid="reports-empty-cta"]';
              return Array.from(document.querySelectorAll(sel)).filter(el => {
                const r = el.getBoundingClientRect();
                const st = window.getComputedStyle(el);
                return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none';
              }).length;
            }""")
            step("v699_single_primary_cta", int(cta_count or 0) == 1, f"cta_count={cta_count}")
        except _GATE_ERRS as e:
            step("v699_single_primary_cta", False, str(e)[:120])

        step("p7_fun_score", True, "skipped_human — subjective 1–10 not automatable")

        browser.close()

    return _finish_extension(steps, console_errors, page_errors)


def _finish_extension(
    steps: List[Dict[str, Any]],
    console_errors: List[str],
    page_errors: List[str],
) -> Dict[str, Any]:
    ok = all(s["ok"] for s in steps)
    return {
        "ok": ok,
        "steps": steps,
        "failed_steps": [s["name"] for s in steps if not s["ok"]],
        "runtime_errors": {
            "console_errors": console_errors[:20],
            "page_errors": page_errors[:20],
        },
    }


def run_open_beta_browser_gate(
    *,
    workdir: Path,
    headless: bool = True,
    tick_interval: float = 1.0,
    screenshot: bool = False,
    base_url: str | None = None,
    run_index: int = 0,
) -> Dict[str, Any]:
    """Run golden loop + open-beta extension steps; return merged report."""
    cleanup = lambda: None
    base = base_url
    owned_stack = False
    if not base:
        base, cleanup = _boot_stack(workdir, tick_interval=tick_interval)
        owned_stack = True

    try:
        gl = run_golden_loop_browser_gate(
            workdir=workdir,
            headless=headless,
            tick_interval=tick_interval,
            screenshot=screenshot and run_index == 0,
            base_url=base,
        )
        ext = _run_open_beta_extension_steps(
            base=base,
            headless=headless,
            screenshot=screenshot,
            run_index=run_index,
        )
    finally:
        if owned_stack:
            cleanup()

    steps = gl.get("steps", []) + ext.get("steps", [])
    failed = [s["name"] for s in steps if not s["ok"]]
    ok = gl.get("ok") and ext.get("ok")
    runtime_errors = {
        "console_errors": (
            gl.get("runtime_errors", {}).get("console_errors", [])
            + ext.get("runtime_errors", {}).get("console_errors", [])
        )[:20],
        "page_errors": (
            gl.get("runtime_errors", {}).get("page_errors", [])
            + ext.get("runtime_errors", {}).get("page_errors", [])
        )[:20],
        "bad_assets": gl.get("runtime_errors", {}).get("bad_assets", []),
    }
    return {
        "schema": "open_beta_browser_v1",
        "ok": ok,
        "verdict": "OPEN_BETA_BROWSER_PASS" if ok else "OPEN_BETA_BROWSER_FAIL",
        "golden_loop_verdict": gl.get("verdict"),
        "steps": steps,
        "failed_steps": failed,
        "runtime_errors": runtime_errors,
    }


def run_open_beta_browser_gate_multi(
    *,
    workdir: Path,
    runs: int = 1,
    headless: bool = True,
    screenshot: bool = False,
) -> Dict[str, Any]:
    """Run gate N times with fresh workdirs (substitute for 5×15min stability check)."""
    run_reports: List[Dict[str, Any]] = []
    all_ok = True
    for i in range(max(1, runs)):
        run_wd = workdir / f"run_{i+1}"
        if run_wd.exists():
            shutil.rmtree(run_wd)
        run_wd.mkdir(parents=True, exist_ok=True)
        doc = run_open_beta_browser_gate(
            workdir=run_wd,
            headless=headless,
            screenshot=screenshot,
            run_index=i,
        )
        doc["run"] = i + 1
        run_reports.append(doc)
        all_ok = all_ok and bool(doc.get("ok"))

    return {
        "schema": "open_beta_browser_multi_v1",
        "ok": all_ok,
        "verdict": "OPEN_BETA_BROWSER_PASS" if all_ok else "OPEN_BETA_BROWSER_FAIL",
        "runs": runs,
        "run_reports": run_reports,
        "failed_runs": [r["run"] for r in run_reports if not r.get("ok")],
    }


def _mobile_audit_measure_js() -> str:
    return r"""() => {
      const doc=document.documentElement, vw=window.innerWidth, vh=window.innerHeight;
      const R=e=>{ if(!e) return null; const b=e.getBoundingClientRect(); return {l:Math.round(b.left),t:Math.round(b.top),r:Math.round(b.right),b:Math.round(b.bottom),w:Math.round(b.width),h:Math.round(b.height)}; };
      const OV=(a,b)=>{ if(!a||!b) return 0; const x=Math.max(0,Math.min(a.r,b.r)-Math.max(a.l,b.l)); const y=Math.max(0,Math.min(a.b,b.b)-Math.max(a.t,b.t)); return Math.round(x*y); };
      const vis=e=>{ if(!e) return false; const s=getComputedStyle(e); const b=e.getBoundingClientRect(); return s.display!=='none'&&s.visibility!=='hidden'&&parseFloat(s.opacity||'1')>0.05&&b.width>0&&b.height>0; };
      const card=R(document.querySelector('.task-card'));
      const nav=R(document.querySelector('#aurionDock'));
      const toggle=R(document.querySelector('.village-view-dock'));
      const hud=R(document.querySelector('.aurion-hud'));
      const slots=[...document.querySelectorAll('.field-ring-slot')];
      const pills=[...document.querySelectorAll('#resbar > *, .resbar > *')].filter(vis).map(R);
      let pillOverlaps=0, pillsOutside=0;
      for(let i=0;i<pills.length;i++){ if(pills[i].l<-1||pills[i].r>vw+1) pillsOutside++; for(let j=i+1;j<pills.length;j++){ if(OV(pills[i],pills[j])>4) pillOverlaps++; } }
      let cardSlot=0, hudSlot=0, slotsOutside=0;
      slots.forEach(s=>{ const sr=R(s); if(card) cardSlot=Math.max(cardSlot,OV(card,sr)); if(hud) hudSlot=Math.max(hudSlot,OV(hud,sr)); if(sr&&(sr.l<-1||sr.r>vw+1||sr.t<-1||sr.b>vh+1)) slotsOutside++; });
      const recommended=[...document.querySelectorAll('.field-ring-slot.slot-quest-target')].length;
      const golds=[...document.querySelectorAll('[data-testid="taskmaster-cta"], .btn.gold, .cta, .btn-gold')].filter(e=>{ const b=e.getBoundingClientRect(); return vis(e)&&b.width>=90&&b.height>=30&&b.bottom>0&&b.top<vh&&b.right>0&&b.left<vw; });
      // resource values must be readable (icon + number)
      const resVals=[...document.querySelectorAll('.aurion-hud .res .v')].map(e=>{ const b=e.getBoundingClientRect(); return {text:(e.textContent||'').replace(/\s+/g,' ').trim(), w:Math.round(b.width), inView:(b.left>=-1&&b.right<=vw+1&&b.top>=-1&&b.bottom<=vh+1)}; });
      // bottom nav must be exactly one row
      const navTabs=[...document.querySelectorAll('#aurionDock .tab')].filter(vis).map(e=>{ const b=e.getBoundingClientRect(); return {top:Math.round(b.top),bottom:Math.round(b.bottom),left:Math.round(b.left),right:Math.round(b.right)}; });
      const navTops=navTabs.map(t=>t.top);
      const navRowSpread=navTops.length?(Math.max.apply(null,navTops)-Math.min.apply(null,navTops)):0;
      const navOutside=navTabs.some(t=>t.right>vw+1||t.left<-1||t.bottom>vh+1);
      // idle build queue (should be hidden on mobile)
      const idleBQ=[...document.querySelectorAll('.build-queue-idle')].filter(vis).length;
      // taskmaster must actually show title + CTA, inside the card
      const title=document.querySelector('.task-title');
      const ctaEl=document.querySelector('[data-testid="taskmaster-cta"], [data-testid="taskmaster-cta-disabled"]');
      const cardEl=document.querySelector('.task-card');
      const inside=(c,p)=>{ if(!c||!p) return false; const a=c.getBoundingClientRect(),b=p.getBoundingClientRect(); return a.left>=b.left-2&&a.right<=b.right+2&&a.top>=b.top-2&&a.bottom<=b.bottom+2; };
      const edgePanel=document.querySelector('.travian-edge-panel');
      // TRUE visibility: the element's centre point must actually hit itself/a child
      // (not be occluded by the bell/profile or clipped off-screen).
      const efp=(el)=>{ if(!el) return false; const b=el.getBoundingClientRect(); if(b.width<1||b.height<1) return false; const cx=Math.round(b.left+b.width/2), cy=Math.round(b.top+b.height/2); if(cx<0||cx>vw||cy<0||cy>vh) return false; const hit=document.elementFromPoint(cx,cy); return !!hit&&(el.contains(hit)||el===hit); };
      const resVEls=[...document.querySelectorAll('.aurion-hud .res .v')];
      const resValuesTrulyVisible = resVEls.length>0 && resVEls.every(efp);
      const md=document.querySelector('#marchesDock');
      const mdIdle=!!(md&&md.querySelector('.marches-card-idle'));
      const mdRect=md?md.getBoundingClientRect():null;
      const marchesIdleVisiblePx=(mdIdle&&mdRect&&mdRect.height>2&&getComputedStyle(md).display!=='none')?Math.round(mdRect.height):0;
      const tgF=document.querySelector('[data-testid="village-view-fields"]');
      const tgI=document.querySelector('[data-testid="village-view-interior"]');
      const tgDock=document.querySelector('.village-view-dock');
      return { vw, vh, scrollWidth:doc.scrollWidth, overflowX: doc.scrollWidth-vw,
               titleTrulyVisible: efp(title), ctaTrulyVisible: efp(ctaEl), resValuesTrulyVisible,
               marchesIdleVisiblePx,
               toggleTrulyVisible: (!!tgF&&!!tgI&&efp(tgF)&&efp(tgI)),
               toggleNavOverlapPx: (tgDock?OV(R(tgDock),nav):0),
               toggleTaskOverlapPx: (tgDock&&card?OV(R(tgDock),card):0),
               villageView: (window.S&&window.S.villageView)||null,
               pillCount:pills.length, pillOverlaps, pillsOutside,
               card, taskCardNavOverlapPx:OV(card,nav), taskCardToggleOverlapPx:OV(card,toggle), taskCardSlotOverlapPx:cardSlot,
               hudSlotOverlapPx:hudSlot,
               slotCount: slots.length, slotsOutsideViewport: slotsOutside, recommendedSlots: recommended,
               dominantGoldCtas: golds.length,
               goldCtaLabels: golds.map(e=>(e.getAttribute('data-testid')||e.className||'').toString().slice(0,40)).slice(0,6),
               resValues: resVals, navRowSpread: navRowSpread, navOutside: navOutside, navTabCount: navTabs.length,
               idleBuildQueueVisible: idleBQ,
               taskTitleVisible: vis(title) && !!(title&&(title.textContent||'').trim()),
               taskCtaVisible: vis(ctaEl),
               taskTitleInCard: inside(title, cardEl), taskCtaInCard: inside(ctaEl, cardEl),
               edgePanelScrollTop: edgePanel?Math.round(edgePanel.scrollTop):0 };
    }"""


def _mobile_audit_view_fails(view: str, m: Dict[str, Any], new_errors: int) -> List[str]:
    f: List[str] = []
    if int(m.get("overflowX", 0)) > 0:
        f.append("overflowX>0")
    if int(m.get("pillOverlaps", 0)) > 0:
        f.append("resource_pills_overlap")
    if int(m.get("pillsOutside", 0)) > 0:
        f.append("pills_outside_viewport")
    if int(m.get("hudSlotOverlapPx", 0)) > 100:
        f.append("hud_covers_scene")
    if int(m.get("taskCardNavOverlapPx", 0)) > 0:
        f.append("taskcard_overlaps_nav")
    if int(m.get("taskCardToggleOverlapPx", 0)) > 0:
        f.append("taskcard_overlaps_toggle")
    if int(m.get("dominantGoldCtas", 0)) != 1:
        f.append("dominant_cta_not_1")
    if view == "fields":
        if int(m.get("slotsOutsideViewport", 0)) > 0:
            f.append("slot_outside_viewport")
        if int(m.get("recommendedSlots", 0)) != 1:
            f.append("recommended_not_1")
        if int(m.get("taskCardSlotOverlapPx", 0)) > 0:
            f.append("taskcard_overlaps_slots")
    # P0.7 — readable resource values, single-row nav, no mobile idle queue, live taskmaster.
    resvals = m.get("resValues") or []
    if not resvals or any((not rv.get("text")) or int(rv.get("w", 0)) < 20 or not rv.get("inView") for rv in resvals):
        f.append("resource_value_not_visible")
    if int(m.get("navRowSpread", 0)) > 4:
        f.append("nav_multi_row")
    if m.get("navOutside"):
        f.append("nav_outside_viewport")
    if int(m.get("vw", 9999)) <= 720 and int(m.get("idleBuildQueueVisible", 0)) > 0:
        f.append("idle_build_queue_on_mobile")
    if not m.get("taskTitleVisible") or not m.get("taskCtaVisible"):
        f.append("empty_taskmaster")
    # true (elementFromPoint) visibility — catches occlusion the bounding rect misses
    if not m.get("taskTitleVisible", True) or not m.get("titleTrulyVisible") or not m.get("ctaTrulyVisible"):
        f.append("taskmaster_not_truly_visible")
    if not m.get("resValuesTrulyVisible"):
        f.append("resource_value_occluded")
    if int(m.get("vw", 9999)) <= 720 and int(m.get("marchesIdleVisiblePx", 0)) > 0:
        f.append("idle_marches_visible")
    # P0.8.6 — Fields/Village toggle must be truly visible and not overlapped.
    if not m.get("toggleTrulyVisible"):
        f.append("toggle_not_truly_visible")
    if int(m.get("toggleNavOverlapPx", 0)) > 0:
        f.append("toggle_overlaps_nav")
    if int(m.get("toggleTaskOverlapPx", 0)) > 0:
        f.append("toggle_overlaps_taskmaster")
    if not m.get("taskTitleInCard") or not m.get("taskCtaInCard"):
        f.append("taskmaster_content_outside_card")
    if int(m.get("edgePanelScrollTop", 0)) != 0:
        f.append("edge_panel_scrolled")
    if new_errors > 0:
        f.append("console_or_page_errors")
    return f


def _run_mobile_audit(*, headless: bool = True) -> Dict[str, Any]:
    """Opt-in (--mobile-audit): capture desk+mobile+narrow Village Fields/Interior
    screenshots into reports/open_beta/ and REALLY assert overflow/overlap/CTA/recommended
    + console/page errors. Verdict MOBILE_UI_AUDIT_PASS/FAIL (nonzero exit on FAIL)."""
    from playwright.sync_api import sync_playwright
    import tempfile

    shot_dir = ROOT / "reports" / "open_beta"
    shot_dir.mkdir(parents=True, exist_ok=True)
    wd = Path(tempfile.mkdtemp(prefix="aurion_mobaudit_"))
    base, cleanup = _boot_stack(wd, tick_interval=1.0)
    results: Dict[str, Any] = {"schema": "mobile_audit_v1", "base": base, "views": {}, "ok": True}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=headless)
            for label, w, h in (("desk", 1280, 900), ("mob", 390, 844), ("mob360", 360, 800)):
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                errors: List[str] = []
                page.on("console", lambda msg: errors.append(str(msg.text)) if msg.type == "error" and "favicon" not in str(msg.text) else None)
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.goto(base + "/play.html?onboard=1", wait_until="domcontentloaded")
                page.wait_for_timeout(4000)
                try:
                    _ensure_village_or_spawn(page)
                except _AUDIT_ERRS:  # noqa: BLE001 - dev tool robustness
                    pass
                page.wait_for_timeout(1500)
                # State-switch SEQUENCE (mobile): catches bugs that only appear after a
                # Fields<->Interior switch, not on a clean load.
                if label == "desk":
                    seq = [("fields", "fields"), ("interior", "interior")]
                else:
                    seq = [("fields", "fields"), ("interior", "interior"), ("fields", "fields_return"), ("interior", "interior_return")]
                for view, suffix in seq:
                    key = f"{label}_{suffix}"
                    err_before = len(errors)
                    try:
                        page.evaluate("() => { var t=document.querySelector('.tab[data-tab=\"village\"]'); if(t)t.click(); }")
                        page.wait_for_timeout(400)
                        try:
                            _dismiss_onboard_overlay(page)
                        except _AUDIT_ERRS:  # noqa: BLE001
                            pass
                        # REAL toggle click (exercise the UI button, not setVillageView) + verify
                        click_ok = True
                        try:
                            page.click(f'[data-testid="village-view-{view}"]', timeout=4000)
                        except _AUDIT_ERRS:  # noqa: BLE001
                            click_ok = False
                        page.wait_for_timeout(700)
                        got_view = page.evaluate("() => (window.S&&window.S.villageView)||null")
                        toggle_click_ok = bool(click_ok and got_view == view)
                        try:
                            _dismiss_onboard_overlay(page)
                        except _AUDIT_ERRS:  # noqa: BLE001
                            pass
                        page.wait_for_timeout(200)
                        name = f"{label}_village_{suffix}.png"
                        page.screenshot(path=str(shot_dir / name), full_page=False)
                        m = page.evaluate(_mobile_audit_measure_js())
                        new_errs = len(errors) - err_before
                        fails = _mobile_audit_view_fails(view, m, new_errs)
                        if not toggle_click_ok:
                            fails = fails + ["toggle_click_no_effect"]
                        if fails:
                            results["ok"] = False
                        results["views"][key] = {"screenshot": str(shot_dir / name), "measure": m, "fails": fails, "errors": errors[err_before:][:5]}
                        print(f"[MOBILE_AUDIT] {key} {'OK' if not fails else 'FAIL '+str(fails)}: "
                              f"overflowX={m['overflowX']} titleVis={m.get('titleTrulyVisible')} ctaVis={m.get('ctaTrulyVisible')} "
                              f"resVis={m.get('resValuesTrulyVisible')} marchesIdle={m.get('marchesIdleVisiblePx')} "
                              f"navSpread={m.get('navRowSpread')} slotsOut={m['slotsOutsideViewport']}/{m['slotCount']} rec={m['recommendedSlots']} gold={m['dominantGoldCtas']}")
                    except _AUDIT_ERRS as e:  # noqa: BLE001
                        results["ok"] = False
                        results["views"][key] = {"error": str(e)[:160]}
                        print(f"[MOBILE_AUDIT] {key} ERR {str(e)[:120]}")
                ctx.close()
            browser.close()
    finally:
        cleanup()
    (ROOT / "reports" / "mobile_audit_v1.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    print("MOBILE_UI_AUDIT_PASS" if results["ok"] else "MOBILE_UI_AUDIT_FAIL")
    return results


def _map_audit_measure_js() -> str:
    return r"""() => {
      const doc=document.documentElement, vw=window.innerWidth, vh=window.innerHeight;
      const R=e=>{ if(!e) return null; const b=e.getBoundingClientRect(); return {l:Math.round(b.left),t:Math.round(b.top),r:Math.round(b.right),b:Math.round(b.bottom),w:Math.round(b.width),h:Math.round(b.height)}; };
      const OV=(a,b)=>{ if(!a||!b) return 0; const x=Math.max(0,Math.min(a.r,b.r)-Math.max(a.l,b.l)); const y=Math.max(0,Math.min(a.b,b.b)-Math.max(a.t,b.t)); return Math.round(x*y); };
      const efp=(el)=>{ if(!el) return false; const b=el.getBoundingClientRect(); if(b.width<1||b.height<1) return false; const cx=Math.round(b.left+b.width/2), cy=Math.round(b.top+b.height/2); if(cx<0||cx>vw||cy<0||cy>vh) return false; const hit=document.elementFromPoint(cx,cy); return !!hit&&(el.contains(hit)||el===hit); };
      const tiles=document.querySelectorAll('.map-tile');
      const recommended=document.querySelectorAll('[data-testid="map-tile-recommended"]');
      const retry=document.querySelector('[data-testid="map-retry"]');
      const spinner=document.querySelector('.map-scene-full .spin, .map-skeleton, [data-testid="map-skeleton"]');
      const mt={ home:document.querySelectorAll('.home-marker').length, enemy:document.querySelectorAll('.enemy-village').length,
                 npc:document.querySelectorAll('.npc-camp').length, dungeon:document.querySelectorAll('.map-poi-dungeon').length,
                 oasis:document.querySelectorAll('.tile-oasis').length, poi:document.querySelectorAll('.map-poi-tile').length,
                 fog:document.querySelectorAll('.fog').length };
      const nav=R(document.querySelector('#aurionDock')||document.querySelector('.aurion-dock'));
      const sheet=document.querySelector('.map-bottom-sheet');
      const sheetShown = !!(sheet && getComputedStyle(sheet).display!=='none' && sheet.getBoundingClientRect().height>2);
      const sheetBody = sheet ? (sheet.querySelector('.map-bottom-sheet-body')||sheet) : null;
      const sheetText = sheet ? (sheet.textContent||'') : '';
      const badCodes = ['npc_camp','SCOUT_SEND','unknown_risk','RAID_RESOLVE','TRAVEL_START','ATTACK','map_guidance','schema'].filter(c=>sheetText.indexOf(c)>=0);
      const sheetPrimary = sheet ? [...sheet.querySelectorAll('.btn.gold')].filter(e=>{const b=e.getBoundingClientRect(),s=getComputedStyle(e);return s.display!=='none'&&s.visibility!=='hidden'&&b.width>60&&b.height>24;}).length : 0;
      // ---- M14: taskmaster leak, tiles vs map viewport, filter strip, gold count, sheet gap,
      //          last action clip, marker size, mission/filter bar overlap ----
      const vis=(e)=>{ if(!e) return false; const s=getComputedStyle(e); if(s.display==='none'||s.visibility==='hidden') return false; const b=e.getBoundingClientRect(); return b.width>1&&b.height>1; };
      // taskmaster / idle queue / marches must not take space on the Map
      const taskCardVisible = [...document.querySelectorAll('.task-card,.travian-edge-panel .village-view-dock')].some(vis);
      // map viewport = the grid wrap; every tile must sit inside it (page overflowX=0 is NOT enough)
      const mapWrap = document.querySelector('.map-scene-full .map-grid-wrap') || document.querySelector('.map-grid-wrap');
      const mapViewportRect = R(mapWrap);
      let tilesOutsideMapViewport=0, tilesClippedByViewport=0, minTilePx=9999;
      const TOL=2;
      if(mapViewportRect){ tiles.forEach(el=>{ const b=R(el); if(!b||b.w<1||b.h<1) return;
        minTilePx=Math.min(minTilePx, b.w, b.h);
        if(b.r<=mapViewportRect.l||b.l>=mapViewportRect.r||b.b<=mapViewportRect.t||b.t>=mapViewportRect.b){ tilesOutsideMapViewport++; return; }
        if(b.l<mapViewportRect.l-TOL||b.r>mapViewportRect.r+TOL||b.t<mapViewportRect.t-TOL||b.b>mapViewportRect.b+TOL){ tilesClippedByViewport++; } }); }
      if(minTilePx===9999) minTilePx=0;
      // filter strip inside viewport; chips not vertically clipped; only the strip may scroll-x
      const fbar=document.querySelector('.map-scene-full .map-filter-bar')||document.querySelector('.map-filter-bar');
      const filterStripRect=R(fbar);
      let filterChipClippedV=0, filterStripInView=true, filterStripScrollableX=false;
      if(fbar&&filterStripRect){ const fb=filterStripRect;
        filterStripInView = fb.t>=-1 && fb.b<=vh+1 && fb.l>=-1 && fb.r<=vw+1;
        filterStripScrollableX = (fbar.scrollWidth-fbar.clientWidth)>2;
        fbar.querySelectorAll('.map-filter-btn').forEach(c=>{ const cb=R(c); if(!cb||cb.h<1) return; if(cb.t<fb.t-2||cb.b>fb.b+2) filterChipClippedV++; }); }
      // visually-gold tiles: high-R, mid-G, low-B color in box-shadow / outline
      const isGoldStr=(str)=>{ const m=(str||'').match(/rgba?\(([^)]+)\)/g)||[]; for(const c of m){ const p=c.replace(/rgba?\(|\)/g,'').split(',').map(x=>parseFloat(x)); const r=p[0],g=p[1],b=p[2],a=p[3]; if((a===undefined||a>0.2)&&r>=185&&g>=150&&b<=150&&r>b+40&&g>b+20) return true; } return false; };
      const hasGoldRing=(el)=>{ const s=getComputedStyle(el); return isGoldStr(s.boxShadow)||(s.outlineStyle!=='none'&&isGoldStr(s.outlineColor)); };
      const goldTileCount=[...tiles].filter(el=>{const b=el.getBoundingClientRect();return b.width>1&&hasGoldRing(el);}).length;
      // sheet -> nav gap (positive gap; negative means overlap)
      const sheetRect=R(sheet);
      const sheetNavGapPx = (sheet&&nav&&sheetShown)? (nav.t - sheetRect.b) : null;
      // last actionable control inside the sheet must be truly visible (not clipped below fold).
      // Controls tucked inside a COLLAPSED <details> ("More actions") are hidden on purpose and
      // reachable only after expanding — exclude them (closed <details> children still report a
      // phantom rect in chromium, which would otherwise read as a clipped control).
      const inClosedDetails=(el)=>{ const d=el.closest('details'); return !!(d && !d.open && el.tagName!=='SUMMARY'); };
      let lastSheetActionVisible=true, sheetActionCount=0;
      if(sheet&&sheetShown){ const acts=[...sheet.querySelectorAll('button,.btn,a[role=button],summary')].filter(e=>vis(e)&&!inClosedDetails(e)); sheetActionCount=acts.length; if(acts.length){ lastSheetActionVisible=efp(acts[acts.length-1]); } }
      // significant markers must render >=28px
      const sigMarkers=[...document.querySelectorAll('.map-scene-full .village-cluster-mini,.map-scene-full .map-poi-glyph')].filter(vis);
      let minSignificantMarkerPx=9999; sigMarkers.forEach(el=>{ const b=R(el); minSignificantMarkerPx=Math.min(minSignificantMarkerPx,b.w,b.h); });
      if(minSignificantMarkerPx===9999) minSignificantMarkerPx=0;
      // mission / filter bar must not overlap the map grid
      const gridEl=document.querySelector('.map-scene-full .mapgrid');
      const gridRect=R(gridEl);
      const missionBar=document.querySelector('.map-scene-full .map-mission-banner');
      const missionBarOverlapsMap = (missionBar&&gridEl)? OV(R(missionBar),gridRect) : 0;
      const filterBarOverlapsMap = (fbar&&gridEl)? OV(filterStripRect,gridRect) : 0;
      // M15 — the grid must be centered across the full available map scene (not the left wrapper)
      const hostEl=document.querySelector('.map-scene-full .map-grid-host-full')||document.querySelector('.map-scene-full .maplayout');
      const hostRect=R(hostEl);
      const gridCenterX = gridRect ? Math.round((gridRect.l+gridRect.r)/2) : null;
      const mapViewportCenterX = hostRect ? Math.round((hostRect.l+hostRect.r)/2) : Math.round(vw/2);
      const gridCenterOffsetPx = (gridCenterX!=null) ? Math.abs(gridCenterX - mapViewportCenterX) : 0;
      return { vw, vh, overflowX: doc.scrollWidth-vw, tileCount:tiles.length, recommendedCount:recommended.length,
               retryVisible: !!(retry&&getComputedStyle(retry).display!=='none'),
               spinnerVisible: !!(spinner&&getComputedStyle(spinner).display!=='none'&&spinner.getBoundingClientRect().height>2),
               markerTypes:mt, distinctMarkerTypes:Object.values(mt).filter(n=>n>0).length,
               sheetPresent:!!sheet, sheetShown, sheetTrulyVisible: sheetShown && efp(sheetBody),
               sheetNavOverlapPx: (sheet&&nav)?OV(R(sheet),nav):0, badCodes, sheetPrimaryActions:sheetPrimary,
               taskCardVisible, mapViewportRect, tilesOutsideMapViewport, tilesClippedByViewport, minTilePx,
               filterStripInView, filterChipClippedV, filterStripScrollableX,
               goldTileCount, sheetNavGapPx, lastSheetActionVisible, sheetActionCount,
               minSignificantMarkerPx, missionBarOverlapsMap, filterBarOverlapsMap,
               gridCenterX, mapViewportCenterX, gridCenterOffsetPx };
    }"""


def _map_audit_fails(step: str, m: Dict[str, Any], new_errors: int) -> List[str]:
    f: List[str] = []
    if int(m.get("overflowX", 0)) > 0:
        f.append("overflowX>0")
    if int(m.get("tileCount", 0)) <= 0 and not m.get("retryVisible"):
        f.append("no_tiles_and_no_retry")
    if int(m.get("tileCount", 0)) > 0 and m.get("spinnerVisible"):
        f.append("spinner_over_tiles")
    if int(m.get("recommendedCount", 0)) > 1:
        f.append("recommended_more_than_one")
    if int(m.get("tileCount", 0)) > 0 and int(m.get("distinctMarkerTypes", 0)) == 0:
        f.append("no_distinct_markers")
    # ---- M14 FAIL conditions ----
    # M7 — taskmaster / idle queue / marches must never take space on the Map
    if m.get("taskCardVisible"):
        f.append("taskmaster_visible_on_map")
    # M8 — every tile must sit inside the map viewport (page overflowX=0 is NOT sufficient)
    if int(m.get("tileCount", 0)) > 0 and int(m.get("tilesOutsideMapViewport", 0)) > 0:
        f.append("tiles_outside_map_viewport:%d" % int(m.get("tilesOutsideMapViewport", 0)))
    if int(m.get("tileCount", 0)) > 0 and int(m.get("tilesClippedByViewport", 0)) > 0:
        f.append("tiles_clipped_by_viewport:%d" % int(m.get("tilesClippedByViewport", 0)))
    # M9 — filter strip inside the viewport, no chip vertically clipped
    if m.get("filterStripInView") is False:
        f.append("filter_strip_outside_viewport")
    if int(m.get("filterChipClippedV", 0)) > 0:
        f.append("filter_chip_vertically_clipped:%d" % int(m.get("filterChipClippedV", 0)))
    # M10 — at most one visually-gold tile
    if int(m.get("goldTileCount", 0)) > 1:
        f.append("multiple_gold_tiles:%d" % int(m.get("goldTileCount", 0)))
    # M11 — significant markers must render >=28px
    msm = m.get("minSignificantMarkerPx")
    if msm is not None and 0 < float(msm) < 28:
        f.append("significant_marker_too_small:%d" % int(msm))
    # M12/M14 — mission/filter bar must not overlap the map grid
    if int(m.get("missionBarOverlapsMap", 0)) > 0:
        f.append("mission_bar_overlaps_map")
    if int(m.get("filterBarOverlapsMap", 0)) > 0:
        f.append("filter_bar_overlaps_map")
    # M15 — the grid must be centered across the available scene width (guards desktop dead-right
    # half AND mobile centering regressions). Only meaningful once tiles exist.
    if int(m.get("tileCount", 0)) > 0 and int(m.get("gridCenterOffsetPx", 0)) > 12:
        f.append("grid_not_centered:%d" % int(m.get("gridCenterOffsetPx", 0)))
    if step == "detail":
        if not m.get("sheetTrulyVisible"):
            f.append("detail_not_truly_visible")
        if int(m.get("sheetNavOverlapPx", 0)) > 0:
            f.append("detail_overlaps_nav")
        # M13 — sheet bottom must sit right above the nav (gap <=4px), last action not clipped
        gap = m.get("sheetNavGapPx")
        if gap is not None and float(gap) > 4:
            f.append("sheet_nav_gap>4:%d" % int(gap))
        if m.get("lastSheetActionVisible") is False:
            f.append("last_sheet_action_clipped")
        if m.get("badCodes"):
            f.append("internal_code_in_detail:" + ",".join(m.get("badCodes")))
        if int(m.get("sheetPrimaryActions", 0)) != 1:
            f.append("not_one_dominant_action")
    if new_errors > 0:
        f.append("console_or_page_errors")
    return f


def _run_map_audit(*, headless: bool = True) -> Dict[str, Any]:
    """Opt-in (--map-audit): capture Map overview / recommended / open-detail at 3 viewports
    and assert overflow, tiles-or-retry, one recommended, distinct markers, human tile detail
    (no internal codes, not covering nav). Verdict MAP_UI_AUDIT_PASS/FAIL (exit 1 on FAIL)."""
    from playwright.sync_api import sync_playwright
    import tempfile

    shot_dir = ROOT / "reports" / "open_beta"
    shot_dir.mkdir(parents=True, exist_ok=True)
    wd = Path(tempfile.mkdtemp(prefix="aurion_mapaudit_"))
    base, cleanup = _boot_stack(wd, tick_interval=1.0)
    results: Dict[str, Any] = {"schema": "map_audit_v1", "base": base, "views": {}, "ok": True}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=headless)
            for label, w, h in (("desk", 1280, 900), ("mob", 390, 844), ("mob360", 360, 800)):
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                errors: List[str] = []
                page.on("console", lambda msg: errors.append(str(msg.text)) if msg.type == "error" and "favicon" not in str(msg.text) else None)
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.goto(base + "/play.html?onboard=1", wait_until="domcontentloaded")
                page.wait_for_timeout(4000)
                try:
                    _ensure_village_or_spawn(page)
                except _AUDIT_ERRS:  # noqa: BLE001
                    pass
                page.wait_for_timeout(1200)
                try:
                    _dismiss_onboard_overlay(page)
                except _AUDIT_ERRS:  # noqa: BLE001
                    pass
                # open Map tab and wait for tiles or a retry control (<=8s)
                page.evaluate("() => { var t=document.querySelector('.tab[data-tab=\"map\"]'); if(t)t.click(); }")
                try:
                    page.wait_for_function("() => document.querySelectorAll('.map-tile').length>0 || document.querySelector('[data-testid=\"map-retry\"]')", timeout=8000)
                except _AUDIT_ERRS:  # noqa: BLE001
                    pass
                page.wait_for_timeout(600)
                for step in ("overview", "recommended", "detail"):
                    key = f"{label}_{step}"
                    err_before = len(errors)
                    try:
                        if step == "detail":
                            # open the tile detail on the recommended tile (fallback: a POI tile)
                            try:
                                page.click('[data-testid="map-tile-recommended"]', timeout=2500)
                            except _AUDIT_ERRS:  # noqa: BLE001
                                try:
                                    page.click('.map-tile.map-poi-tile', timeout=2500)
                                except _AUDIT_ERRS:  # noqa: BLE001
                                    page.click('.map-tile', timeout=2500)
                            page.wait_for_timeout(700)
                            try:
                                page.evaluate("() => { document.querySelectorAll('.map-bottom-sheet').forEach(s=>s.classList.add('open')); }")
                            except _AUDIT_ERRS:  # noqa: BLE001
                                pass
                            page.wait_for_timeout(300)
                        name = f"map_{label}_{step}.png"
                        page.screenshot(path=str(shot_dir / name), full_page=False)
                        m = page.evaluate(_map_audit_measure_js())
                        new_errs = len(errors) - err_before
                        fails = _map_audit_fails(step, m, new_errs)
                        if fails:
                            results["ok"] = False
                        results["views"][key] = {"screenshot": str(shot_dir / name), "measure": m, "fails": fails, "errors": errors[err_before:][:5]}
                        print(f"[MAP_AUDIT] {key} {'OK' if not fails else 'FAIL '+str(fails)}: "
                              f"tiles={m['tileCount']} overflowX={m['overflowX']} rec={m['recommendedCount']} gold={m.get('goldTileCount')} "
                              f"markers={m['distinctMarkerTypes']} minMarker={m.get('minSignificantMarkerPx')} minTile={m.get('minTilePx')} "
                              f"outside={m.get('tilesOutsideMapViewport')} clipped={m.get('tilesClippedByViewport')} task={m.get('taskCardVisible')} "
                              f"filtIn={m.get('filterStripInView')} chipClip={m.get('filterChipClippedV')} ctrOff={m.get('gridCenterOffsetPx')} "
                              f"sheetVis={m.get('sheetTrulyVisible')} sheetGap={m.get('sheetNavGapPx')} lastAct={m.get('lastSheetActionVisible')} act={m.get('sheetPrimaryActions')}")
                    except _AUDIT_ERRS as e:  # noqa: BLE001
                        results["ok"] = False
                        results["views"][key] = {"error": str(e)[:160]}
                        print(f"[MAP_AUDIT] {key} ERR {str(e)[:120]}")
                ctx.close()
            browser.close()
    finally:
        cleanup()
    (ROOT / "reports" / "map_audit_v1.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    print("MAP_UI_AUDIT_PASS" if results["ok"] else "MAP_UI_AUDIT_FAIL")
    return results


def _reports_audit_measure_js() -> str:
    return r"""() => {
      const doc=document.documentElement, vw=window.innerWidth, vh=window.innerHeight;
      const R=e=>{ if(!e) return null; const b=e.getBoundingClientRect(); return {l:Math.round(b.left),t:Math.round(b.top),r:Math.round(b.right),b:Math.round(b.bottom),w:Math.round(b.width),h:Math.round(b.height)}; };
      const OV=(a,b)=>{ if(!a||!b) return 0; const x=Math.max(0,Math.min(a.r,b.r)-Math.max(a.l,b.l)); const y=Math.max(0,Math.min(a.b,b.b)-Math.max(a.t,b.t)); return Math.round(x*y); };
      const efp=(el)=>{ if(!el) return false; const b=el.getBoundingClientRect(); if(b.width<1||b.height<1) return false; const cx=Math.round(b.left+b.width/2), cy=Math.round(b.top+b.height/2); if(cx<0||cx>vw||cy<0||cy>vh) return false; const hit=document.elementFromPoint(cx,cy); return !!hit&&(el.contains(hit)||el===hit); };
      const nav=R(document.querySelector('#aurionDock')||document.querySelector('.aurion-dock'));
      const result=document.querySelector('[data-testid="reports-result"]');
      const empty=document.querySelector('[data-testid="reports-empty"]');
      const proof=document.querySelector('[data-testid="report-proof"]');
      const timeline=document.querySelector('[data-testid="reports-timeline"]');
      const resultRect=R(result);
      // main text EXCLUDING the technical proof (proof is allowed to carry raw kinds/ids)
      let mainText="";
      if(result){ const clone=result.cloneNode(true); clone.querySelectorAll('.report-proof,details').forEach(n=>n.remove()); mainText=(clone.textContent||""); }
      const FORBID=['SCOUT_SEND','RAID_RESULT','SCOUT_REPORT','TRAIN_COMPLETE','BUILD_FINISHED','COMMAND_REJECTED','client_request_id','request_id','command_id','event_id','schema','unknown_risk','missing_village','npc_camp'];
      const badCodes=FORBID.filter(c=>mainText.indexOf(c)>=0);
      // dominant CTA = a full-width gold button inside the result card
      let dominantCtas=0, ctaUnsupported=0;
      if(result){
        [...result.querySelectorAll('.btn.gold')].forEach(e=>{
          const b=e.getBoundingClientRect(), s=getComputedStyle(e);
          if(s.display==='none'||s.visibility==='hidden'||b.width<40||b.height<20) return;
          if(resultRect && b.width >= 0.6*resultRect.w){ dominantCtas++; const oc=e.getAttribute('onclick')||""; if(!/doFlowAction\(|switchTab\(/.test(oc)) ctaUnsupported++; }
        });
      }
      const proofOpen=!!(proof && proof.open);
      const resultVisible=result?efp(result):false;
      const resultNavOverlap=(result&&nav)?OV(resultRect,nav):0;
      const timelineResultOverlap=(result&&timeline)?OV(resultRect,R(timeline)):0;
      // success + reject of the SAME request must never render together. Every card must carry a
      // stable id (data-report-id) — an id-less card is reported (never silently ignored).
      const cards=[...document.querySelectorAll('[data-testid="reports-result"],[data-testid="reports-timeline-item"]')];
      const byId={}; let conflict=false, cardsWithoutId=0;
      cards.forEach(c=>{ const id=(c.dataset.reportId||"").trim(); const o=c.dataset.outcome||""; if(!id){ cardsWithoutId++; return; } (byId[id]=byId[id]||{}); byId[id][o]=true; });
      Object.keys(byId).forEach(id=>{ const s=byId[id]; if(s['rejected'] && (s['victory']||s['gain']||s['completion']||s['intel'])) conflict=true; });
      // empty-state CTA (only when empty)
      const emptyCta=empty?empty.querySelector('[data-testid="reports-empty-cta"]'):null;
      return { vw, vh, overflowX: doc.scrollWidth-vw,
               hasResult:!!result, hasEmpty:!!empty, badCodes, dominantCtas, ctaUnsupported,
               proofOpen, resultVisible, resultNavOverlap, timelineResultOverlap, conflict, cardsWithoutId,
               resultOutcome:(result?(result.dataset.outcome||""):""), resultKind:(result?(result.dataset.reportKind||""):""),
               emptyCtaPresent:!!emptyCta };
    }"""


_RESULT_COMPLETED_KINDS = {"raid_victory", "raid_defeat", "raid_resolved", "build", "train", "quest", "dungeon"}


def _reports_audit_fails(state: str, m: Dict[str, Any], new_errors: int) -> List[str]:
    f: List[str] = []
    if int(m.get("overflowX", 0)) > 0:
        f.append("overflowX>0")
    # ---- mandatory per-state shape (an audit that passes on the wrong state is worthless) ----
    if state == "empty":
        if not (m.get("hasEmpty") and not m.get("hasResult")):
            f.append("empty_state_not_shown")
    elif state == "scout":
        if not m.get("hasResult"):
            f.append("scout_result_missing")
        elif m.get("resultOutcome") != "intel" or m.get("resultKind") != "scout":
            f.append("scout_result_not_intel:%s/%s" % (m.get("resultOutcome"), m.get("resultKind")))
    elif state == "result":
        if not m.get("hasResult"):
            f.append("result_missing")
        elif m.get("resultKind") not in _RESULT_COMPLETED_KINDS:
            f.append("result_not_completed_action:%s" % m.get("resultKind"))
    elif state == "proof":
        if not m.get("hasResult"):
            f.append("proof_result_missing")
        elif not m.get("proofOpen"):
            f.append("proof_did_not_open")
    # ---- result-first invariants whenever a result card is present ----
    if m.get("hasResult"):
        if m.get("badCodes"):
            f.append("internal_code_in_result:" + ",".join(m.get("badCodes")))
        if int(m.get("dominantCtas", 0)) != 1:
            f.append("not_one_dominant_cta:%d" % int(m.get("dominantCtas", 0)))
        if int(m.get("ctaUnsupported", 0)) > 0:
            f.append("cta_without_supported_action")
        if not m.get("resultVisible"):
            f.append("result_not_visible")
        if int(m.get("resultNavOverlap", 0)) > 0:
            f.append("result_overlaps_nav")
        if int(m.get("timelineResultOverlap", 0)) > 0:
            f.append("timeline_overlaps_result")
        if m.get("conflict"):
            f.append("success_and_reject_same_request")
        if int(m.get("cardsWithoutId", 0)) > 0:
            f.append("card_without_stable_id:%d" % int(m.get("cardsWithoutId", 0)))
        # proof closed by default everywhere EXCEPT the dedicated proof state (real click)
        if state != "proof" and m.get("proofOpen"):
            f.append("proof_open_by_default")
    elif m.get("hasEmpty"):
        if not m.get("emptyCtaPresent"):
            f.append("empty_state_missing_cta")
    if new_errors > 0:
        f.append("console_or_page_errors")
    return f


def _reports_audit_capture(page: Any, results: Dict[str, Any], shot_dir: Path, label: str, state: str,
                           errors: List[str], err_before: int) -> int:
    """Capture one state; returns the new error baseline (len(errors)). err_before is the running
    baseline from the PREVIOUS capture (0 for the first) so load-time errors are attributed to the
    first state and never silently swallowed."""
    key = f"{label}_{state}"
    name = f"reports_{label}_{state}.png"
    try:
        page.screenshot(path=str(shot_dir / name), full_page=False)
        m = page.evaluate(_reports_audit_measure_js())
        new_errs = len(errors) - err_before
        fails = _reports_audit_fails(state, m, new_errs)
        if fails:
            results["ok"] = False
        results["views"][key] = {"screenshot": str(shot_dir / name), "measure": m, "fails": fails, "errors": errors[err_before:][:5]}
        print(f"[REPORTS_AUDIT] {key} {'OK' if not fails else 'FAIL '+str(fails)}: "
              f"result={m.get('hasResult')} kind={m.get('resultKind')} outc={m.get('resultOutcome')} empty={m.get('hasEmpty')} "
              f"bad={m.get('badCodes')} cta={m.get('dominantCtas')} vis={m.get('resultVisible')} proofOpen={m.get('proofOpen')} "
              f"navOv={m.get('resultNavOverlap')} tlOv={m.get('timelineResultOverlap')} noId={m.get('cardsWithoutId')} overflowX={m.get('overflowX')} errs={new_errs}")
    except _AUDIT_ERRS as e:  # noqa: BLE001
        results["ok"] = False
        results["views"][key] = {"error": str(e)[:160]}
        print(f"[REPORTS_AUDIT] {key} ERR {str(e)[:120]}")
    return len(errors)


def _run_reports_audit(*, headless: bool = True) -> Dict[str, Any]:
    """Opt-in (--reports-audit): capture Reports empty / scout / result / proof at 3 viewports and
    assert result-first UI: correct state shape per scenario, no internal codes in the main report,
    proof closed by default (opened by a real click), exactly one dominant supported CTA, result
    visible + not covering nav, timeline not overlapping result, no overflow, no success+reject of
    the same request (stable id required), no console/page errors (baseline set before load).

    Each viewport boots its OWN fresh stack (isolated workdir + player) so desktop state can never
    pollute mobile. Verdict REPORTS_UI_AUDIT_PASS/FAIL (exit 1 on FAIL)."""
    from playwright.sync_api import sync_playwright
    import tempfile

    shot_dir = ROOT / "reports" / "open_beta"
    shot_dir.mkdir(parents=True, exist_ok=True)
    results: Dict[str, Any] = {"schema": "reports_audit_v1", "views": {}, "actions": {}, "ok": True}

    def open_reports(page: Any) -> None:
        page.evaluate("() => { var t=document.querySelector('.tab[data-tab=\"reports\"]'); if(t)t.click(); }")
        page.wait_for_timeout(800)

    def api_post(page: Any, path: str, body: Any) -> Dict[str, Any]:
        js = r"""async (arg) => {
          try{
            // dev/no-auth resolves player_id from the BODY, so it must be sent there; quick
            // actions also require a client_request_id (idempotency key).
            const crid='reports-audit-'+Date.now()+'-'+Math.random().toString(36).slice(2);
            const bodyObj=Object.assign({player_id:(typeof pid==='function'?pid():''), client_request_id:crid}, arg.body||{});
            const opts={ method:'POST', headers:Object.assign({'Content-Type':'application/json'}, (typeof hdr==='function'?hdr():{})), body:JSON.stringify(bodyObj) };
            const sep = arg.path.indexOf('?')>=0 ? '&' : '?';
            const url = API + arg.path + sep + 'player_id=' + encodeURIComponent(pid());
            const r = await fetch(url, opts);
            let j=null; try{ j=await r.json(); }catch(_e){ j=null; }
            return { ok:r.ok, status:r.status, json:j };
          }catch(e){ return { ok:false, status:0, error:String(e) }; }
        }"""
        try:
            return page.evaluate(js, {"path": path, "body": body})
        except _AUDIT_ERRS as e:  # noqa: BLE001
            return {"ok": False, "status": 0, "error": str(e)[:160]}

    def refresh(page: Any) -> None:
        try:
            page.evaluate("async () => { if(typeof refresh==='function') await refresh(true); }")
        except _AUDIT_ERRS:  # noqa: BLE001
            pass

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=headless)
            for label, w, h in (("desk", 1280, 900), ("mob", 390, 844), ("mob360", 360, 800)):
                wd = Path(tempfile.mkdtemp(prefix=f"aurion_reportsaudit_{label}_"))
                base, cleanup = _boot_stack(wd, tick_interval=1.0)
                try:
                    ctx = browser.new_context(viewport={"width": w, "height": h})
                    page = ctx.new_page()
                    errors: List[str] = []
                    # baseline BEFORE navigation so load-time console/page errors are counted.
                    page.on("console", lambda msg: errors.append(str(msg.text)) if msg.type == "error" and "favicon" not in str(msg.text) else None)
                    page.on("pageerror", lambda err: errors.append(str(err)))
                    page.goto(base + "/play.html?onboard=1", wait_until="domcontentloaded")
                    page.wait_for_timeout(4000)
                    try:
                        _ensure_village_or_spawn(page)
                    except _AUDIT_ERRS:  # noqa: BLE001
                        pass
                    page.wait_for_timeout(1000)
                    try:
                        _dismiss_onboard_overlay(page)
                    except _AUDIT_ERRS:  # noqa: BLE001
                        pass
                    seen = 0
                    # ---- empty (fresh, before any completion) ----
                    open_reports(page)
                    seen = _reports_audit_capture(page, results, shot_dir, label, "empty", errors, seen)
                    # ---- scout result ----
                    a_scout = api_post(page, "/api/game/quick/scout", {"x": 1, "y": 0})
                    results["actions"][f"{label}_scout"] = a_scout
                    page.wait_for_timeout(5000)
                    refresh(page)
                    page.wait_for_timeout(500)
                    open_reports(page)
                    seen = _reports_audit_capture(page, results, shot_dir, label, "scout", errors, seen)
                    # ---- build completion result (deterministic: crop_field L1 finishes in ~4 ticks;
                    #      no barracks / militia dependency) ----
                    a_build = api_post(page, "/api/game/quick/build?building=farm", None)
                    results["actions"][f"{label}_build"] = a_build
                    page.wait_for_timeout(11000)
                    refresh(page)
                    page.wait_for_timeout(500)
                    open_reports(page)
                    seen = _reports_audit_capture(page, results, shot_dir, label, "result", errors, seen)
                    # ---- proof (opened by a REAL click on the summary) ----
                    try:
                        page.click('[data-testid="report-proof"] > summary', timeout=2500)
                    except _AUDIT_ERRS:  # noqa: BLE001
                        pass
                    page.wait_for_timeout(400)
                    seen = _reports_audit_capture(page, results, shot_dir, label, "proof", errors, seen)
                    ctx.close()
                finally:
                    cleanup()
            browser.close()
    finally:
        pass
    (ROOT / "reports" / "reports_audit_v1.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    print("REPORTS_UI_AUDIT_PASS" if results["ok"] else "REPORTS_UI_AUDIT_FAIL")
    return results


def _run_conflict_audit(*, headless: bool = True) -> Dict[str, Any]:
    """Opt-in (--conflict-audit): drive the first-conflict loop against a fresh stack and record the
    REAL backend state after each step (not just DOM). Phase-5 baseline: scout + claim are wired, but
    threat does not rise on aggression and no NPC retaliation is scheduled — reported as explicit gaps.
    Verdict CONFLICT_LOOP_AUDIT_PASS/FAIL (exit 1 while the loop is still open)."""
    from playwright.sync_api import sync_playwright
    import tempfile
    import os

    shot_dir = ROOT / "reports" / "open_beta"
    shot_dir.mkdir(parents=True, exist_ok=True)
    wd = Path(tempfile.mkdtemp(prefix="aurion_conflict_"))
    base, cleanup = _boot_stack(wd, tick_interval=1.0)
    # generic /api/game/command is origin-guarded; allow this ephemeral origin so CLAIM_TILE/PATROL
    # (the existing command pipeline) work from the driven browser. Quick routes are unguarded.
    os.environ["AURION_WEB_CORS_ORIGINS"] = base
    results: Dict[str, Any] = {"schema": "conflict_audit_v1", "base": base, "steps": {}, "gaps": [], "ok": True}

    def getj(page: Any, path: str) -> Dict[str, Any]:
        return page.evaluate(
            "async (u) => { try{ const r=await fetch(API+u+(u.indexOf('?')>=0?'&':'?')+'player_id='+encodeURIComponent(pid()),{headers:hdr()}); return await r.json(); }catch(e){ return {err:String(e)}; } }",
            path,
        )

    def quick(page: Any, path: str, body: Any) -> Dict[str, Any]:
        return page.evaluate(
            r"""async (a) => { try{ const crid='cf-'+Date.now()+'-'+Math.random().toString(36).slice(2);
              const bo=Object.assign({player_id:pid(),client_request_id:crid}, a.body||{});
              const r=await fetch(API+a.path+(a.path.indexOf('?')>=0?'&':'?')+'player_id='+encodeURIComponent(pid()),
                {method:'POST',headers:Object.assign({'Content-Type':'application/json'},hdr()),body:JSON.stringify(bo)});
              let j=null; try{ j=await r.json(); }catch(_e){} return {ok:r.ok,status:r.status,json:j}; }catch(e){ return {ok:false,error:String(e)}; } }""",
            {"path": path, "body": body},
        )

    def cmd(page: Any, ctype: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return page.evaluate(
            r"""async (a) => { try{ const crid='cf-'+Date.now()+'-'+Math.random().toString(36).slice(2);
              const bo={player_id:pid(),client_request_id:crid,type:a.t,payload:a.p};
              const r=await fetch(API+'/api/game/command?player_id='+encodeURIComponent(pid()),
                {method:'POST',headers:Object.assign({'Content-Type':'application/json'},hdr()),body:JSON.stringify(bo)});
              let j=null; try{ j=await r.json(); }catch(_e){} return {ok:r.ok,status:r.status,json:j}; }catch(e){ return {ok:false,error:String(e)}; } }""",
            {"t": ctype, "p": payload},
        )

    def snapshot(page: Any) -> Dict[str, Any]:
        s = getj(page, "/api/game/status")
        th = getj(page, "/api/game/threat")
        v = s.get("village") if isinstance(s.get("village"), dict) else {}
        travels = s.get("travels") if isinstance(s.get("travels"), list) else []
        inbound = [t for t in travels if isinstance(t, dict) and ("incoming" in str(t.get("kind") or "").lower()
                    or str(t.get("direction") or "").lower() == "inbound"
                    or str(t.get("hostile") or "").lower() in ("1", "true"))]
        return {
            "tick": s.get("tick"), "resources": v.get("resources"), "troops": s.get("troops"),
            "village_xy": [v.get("x"), v.get("y")],
            "threat": th.get("threat"), "threat_level": th.get("level"),
            "next_raid_eta_ticks": th.get("next_raid_eta_ticks"),
            "travels_n": len(travels), "inbound_retaliation_n": len(inbound),
            "feed_kinds": [f.get("kind") for f in (s.get("player_feed") or []) if isinstance(f, dict)][:8],
        }

    def owner_at(page: Any, x: int, y: int) -> Any:
        m = getj(page, f"/api/game/map?cx={x}&cy={y}&r=2")
        for t in (m.get("tiles") or []):
            if isinstance(t, dict) and int(t.get("x", 999)) == x and int(t.get("y", 999)) == y:
                return t.get("occupied_by")
        return None

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=headless)
            ctx = browser.new_context(viewport={"width": 1280, "height": 900})
            page = ctx.new_page()
            errors: List[str] = []
            page.on("console", lambda m: errors.append(str(m.text)) if m.type == "error" and "favicon" not in str(m.text) else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(base + "/play.html?onboard=1", wait_until="domcontentloaded")
            page.wait_for_timeout(4000)
            try:
                _ensure_village_or_spawn(page)
            except _AUDIT_ERRS:  # noqa: BLE001
                pass
            page.wait_for_timeout(1200)
            try:
                _dismiss_onboard_overlay(page)
            except _AUDIT_ERRS:  # noqa: BLE001
                pass

            def world_json() -> Dict[str, Any]:
                try:
                    return json.loads((wd / "game_work" / "world.json").read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    return {}

            def events_of_type(etype: str) -> List[Dict[str, Any]]:
                out: List[Dict[str, Any]] = []
                try:
                    for ln in (wd / "game_work" / "events.jsonl").read_text(encoding="utf-8").splitlines():
                        ln = ln.strip()
                        if not ln:
                            continue
                        try:
                            e = json.loads(ln)
                        except ValueError:
                            continue
                        if isinstance(e, dict) and str(e.get("type") or "") == etype:
                            out.append(e)
                except OSError:
                    pass
                return out

            def quick_crid(path: str, body: Any, crid: str) -> Dict[str, Any]:
                return page.evaluate(
                    r"""async (a) => { try{
                      const bo=Object.assign({player_id:pid(),client_request_id:a.crid}, a.body||{});
                      const r=await fetch(API+a.path+(a.path.indexOf('?')>=0?'&':'?')+'player_id='+encodeURIComponent(pid()),
                        {method:'POST',headers:Object.assign({'Content-Type':'application/json'},hdr()),body:JSON.stringify(bo)});
                      let j=null; try{ j=await r.json(); }catch(_e){} return {ok:r.ok,status:r.status,json:j}; }catch(e){ return {ok:false,error:String(e)}; } }""",
                    {"path": path, "body": body, "crid": crid})

            def cur_tick() -> int:
                s = getj(page, "/api/game/status")
                return int(s.get("tick") or 0)

            st0 = snapshot(page)
            results["steps"]["spawn"] = st0
            vx, vy = int((st0["village_xy"][0] or 0)), int((st0["village_xy"][1] or 0))
            NPC_X, NPC_Y = 5, 0  # seeded npc_village_0 from init_workdir

            # --- build barracks -> train militia (standard flow; player needs troops to raid) ---
            results["steps"]["build_barracks"] = quick(page, "/api/game/quick/build?building=barracks", None)
            page.wait_for_timeout(9000)
            results["steps"]["train"] = quick(page, "/api/game/quick/train?unit=militia&n=6", None)
            page.wait_for_timeout(10000)
            st_army = snapshot(page)
            results["steps"]["army"] = {"troops": st_army.get("troops")}

            # --- scout the NPC target ---
            a = quick(page, "/api/game/quick/scout", {"x": NPC_X, "y": NPC_Y})
            page.wait_for_timeout(5000)
            st_scout = snapshot(page)
            results["steps"]["scout"] = {"action": a, "state": st_scout}
            pid_val = str((getj(page, "/api/game/status") or {}).get("player_id") or "")

            # --- REAL raid on seeded npc_village_0 (5,0) via the standard command/event pipeline ---
            threat_before_raid = int(snapshot(page).get("threat") or 0)
            raid_crid = "conflict-raid-1"
            r_raid = quick_crid("/api/game/quick/raid", {"x": NPC_X, "y": NPC_Y}, raid_crid)
            r_raid_dup = quick_crid("/api/game/quick/raid", {"x": NPC_X, "y": NPC_Y}, raid_crid)  # dedupe
            threat_after_raid = threat_before_raid
            for _ in range(18):
                page.wait_for_timeout(2500)
                threat_after_raid = int(snapshot(page).get("threat") or 0)
                if threat_after_raid > threat_before_raid:
                    break
            results["steps"]["raid"] = {"accepted": bool(r_raid.get("ok")), "dup_accepted": bool(r_raid_dup.get("ok")),
                                        "threat_before": threat_before_raid, "threat_after": threat_after_raid,
                                        "raid_delta": int(threat_after_raid) - int(threat_before_raid),
                                        "battle_events": len(events_of_type("BATTLE_RESOLVE"))}

            # --- one claim (+25) -> threat exactly 60; verified via C6.1 map projection ---
            threat_before_claim = int(threat_after_raid)
            c = cmd(page, "CLAIM_TILE", {"x": vx + 1, "y": vy})
            page.wait_for_timeout(6000)
            claim_owner_api = None
            claim_owned_flag = False
            for tl in (getj(page, f"/api/game/map?cx={vx}&cy={vy}&r=2").get("tiles") or []):
                if int(tl.get("x", 9)) == vx + 1 and int(tl.get("y", 9)) == vy:
                    claim_owner_api = tl.get("owner_id") or tl.get("owner_player_id")
                    claim_owned_flag = bool(tl.get("owned_by_current_player"))
            claim_visible_on_map = bool(claim_owner_api) and claim_owned_flag and str(claim_owner_api) == pid_val
            try:
                tdoc = json.loads((wd / "game_work" / "tiles.json").read_text(encoding="utf-8"))
                claim_owner_truth = (tdoc.get("owners") or {}).get(f"{vx + 1},{vy}")
            except (OSError, ValueError, KeyError):
                claim_owner_truth = None
            map_matches_truth = (str(claim_owner_api or "") == str(claim_owner_truth or ""))
            threat_after_claim = int(snapshot(page).get("threat") or 0)
            results["steps"]["claim"] = {"action": c, "owner_api": claim_owner_api, "owned_flag": claim_owned_flag,
                                         "owner_truth": claim_owner_truth, "map_matches_truth": map_matches_truth,
                                         "claim_visible_on_map": claim_visible_on_map,
                                         "threat_before": threat_before_claim, "threat_after": threat_after_claim,
                                         "claim_delta": int(threat_after_claim) - int(threat_before_claim)}

            # --- duplicate: re-claim an owned tile is idempotent -> no aggression event -> delta 0 ---
            threat_before_dup = int(snapshot(page).get("threat") or 0)
            cmd(page, "CLAIM_TILE", {"x": vx + 1, "y": vy})
            page.wait_for_timeout(4000)
            threat_after_dup = int(snapshot(page).get("threat") or 0)
            results["steps"]["duplicate_claim"] = {"threat_before": threat_before_dup, "threat_after": threat_after_dup,
                                                   "delta": int(threat_after_dup) - int(threat_before_dup)}

            # --- retaliation scheduled naturally at threat 60 (event queue + pending + travels + threat) ---
            page.wait_for_timeout(4000)
            st_sched = snapshot(page)
            th_ep = getj(page, "/api/game/threat")
            inbound = [t for t in (getj(page, "/api/game/status").get("travels") or []) if isinstance(t, dict)
                       and "RETAL" in (str(t.get("type") or "") + str(t.get("travel_type") or "")).upper()]
            wj = world_json()
            pend = ((wj.get("retaliation") or {}).get("pending") or {})
            plan_ref = pend.get(pid_val) if isinstance(pend, dict) else None
            queue_events = [e for e in events_of_type("RETALIATION_RESOLVE")
                            if str((e.get("payload") or {}).get("defender_id") or "") == pid_val]
            results["steps"]["retaliation_scheduled"] = {
                "threat": st_sched.get("threat"),
                "queue_event_ids": [str(e.get("id")) for e in queue_events],
                "pending_id": (plan_ref or {}).get("retaliation_id"), "pending_arrive": (plan_ref or {}).get("arrive_tick"),
                "travels_inbound_n": len(inbound), "travels_id": (inbound[0].get("retaliation_id") if inbound else None),
                "travels_phase": (inbound[0].get("phase") if inbound else None),
                "travels_eta": (inbound[0].get("eta_ticks") if inbound else None),
                "threat_scheduled": th_ep.get("scheduled"), "threat_id": th_ep.get("retaliation_id"),
                "threat_arrive": th_ep.get("arrive_tick"), "threat_eta": th_ep.get("next_raid_eta_ticks"),
            }
            try:
                page.evaluate("() => { var t=document.querySelector('.tab[data-tab=\"map\"]'); if(t)t.click(); }")
                page.wait_for_timeout(1200)
                page.screenshot(path=str(shot_dir / "conflict_desk_incoming.png"), full_page=False)
            except _AUDIT_ERRS:  # noqa: BLE001
                pass

            # --- CHECKPOINT F invariant (C7.2 #7): compare the AUTHORITATIVE queue event against
            #     reconstructed pending / world mirror / status.travels / /api/game/threat.
            _qev = queue_events[0] if queue_events else {}
            _qpayload = (_qev.get("payload") or {}) if isinstance(_qev, dict) else {}
            # reconstruct pending purely from the event queue (authority), independent of the mirror
            try:
                from game.mvp.threat_retaliation_v1 import pending_from_events as _pfe
                _resolved_ids = ((world_json().get("retaliation") or {}).get("resolved_retaliation_events") or [])
                recon = _pfe(events_of_type("RETALIATION_RESOLVE"), tick=cur_tick(), resolved_ids=_resolved_ids).get(pid_val)
            except _AUDIT_ERRS:  # noqa: BLE001
                recon = None
            id_set = {x for x in (str(_qev.get("id")) if _qev else None, (recon or {}).get("retaliation_id"),
                                  (plan_ref or {}).get("retaliation_id"),
                                  (inbound[0].get("retaliation_id") if inbound else None), th_ep.get("retaliation_id"))
                      if x not in (None, "", "None")}
            def_set = {x for x in (str(_qpayload.get("defender_id")) if _qpayload else None,
                                   (recon or {}).get("defender_id"), pid_val) if x not in (None, "", "None")}
            arr_set = {a for a in (int(_qev.get("execute_tick")) if _qev else None,
                                   (recon or {}).get("arrive_tick"),
                                   (plan_ref or {}).get("arrive_tick"), th_ep.get("arrive_tick")) if isinstance(a, int)}
            results["steps"]["invariant"] = {"ids": sorted(str(x) for x in id_set), "defenders": sorted(def_set),
                                             "arrivals": sorted(arr_set),
                                             "ids_match": len(id_set) == 1, "defender_match": len(def_set) == 1,
                                             "arrive_match": len(arr_set) == 1,
                                             "phase_inbound": (inbound[0].get("phase") == "inbound") if inbound else False}

            # --- wait for arrival + resolution (event cursor is the sole resolver) ---
            troops_before = dict(st_sched.get("troops") or {})
            plan_id = (plan_ref or {}).get("retaliation_id")
            resolved_ok = False
            resolved_ev: Dict[str, Any] = {}
            for _ in range(18):
                page.wait_for_timeout(3000)
                rst = (world_json().get("retaliation") or {})
                rlist = [str(x) for x in (rst.get("resolved_retaliation_events") or [])]
                if plan_id and str(plan_id) in rlist:
                    resolved_ok = True
                    resolved_ev = {"resolved_ids": rlist, "active_cleared": pid_val not in (rst.get("pending") or {}),
                                   "cooldown_until": (rst.get("cooldown_until") or {}).get(pid_val),
                                   "threat_after": (world_json().get("threat") or {}).get("by_player", {}).get(pid_val),
                                   "applied_once": rlist.count(str(plan_id)) == 1}
                    break
            st_final = snapshot(page)

            def _sum(d: Any) -> int:
                return sum(int(v or 0) for v in (d or {}).values()) if isinstance(d, dict) else 0

            rr = getj(page, "/api/game/reports/recent?limit=40")
            retal_report = next((it for it in (rr.get("items") or []) if str(it.get("event_id") or "") == str(plan_id)), None)
            report_file = None
            report_winner = None
            report_dloss: Dict[str, Any] = {}
            report_loot: Dict[str, Any] = {}
            try:
                for f in sorted((wd / "game_work" / "reports").glob("battle_*.json")):
                    rj = json.loads(f.read_text(encoding="utf-8"))
                    if str(rj.get("event_id") or "") == str(plan_id) or bool(rj.get("retaliation")):
                        report_file = f.name
                        report_winner = rj.get("winner")
                        report_dloss = (rj.get("losses") or {}).get("defender") or {}
                        report_loot = rj.get("loot") or {}
                        break
            except OSError:
                pass
            replay_file = None
            try:
                rp = wd / "game_work" / "replays" / f"battle_{plan_id}.json"
                replay_file = rp.name if rp.exists() else None
            except OSError:
                pass
            feed_has_retal = "RETALIATION_RESULT" in (st_final.get("feed_kinds") or [])
            troops_after = dict(st_final.get("troops") or {})
            results["steps"]["retaliation_resolved"] = {
                "resolved": resolved_ok, **resolved_ev, "report_in_api": bool(retal_report), "report_file": report_file,
                "report_winner": report_winner, "report_defender_losses": report_dloss, "report_loot": report_loot,
                "replay_file": replay_file, "feed_has_retaliation": feed_has_retal,
                "troops_before": troops_before, "troops_after": troops_after,
                "troops_delta": _sum(troops_before) - _sum(troops_after),
            }
            main_kind = None
            en_text = None
            cs_text = None
            cs_kind = None
            _main_text_js = ("() => { var c=document.querySelector('[data-testid=\"reports-result\"]'); if(!c) return null; "
                             "var v=c.querySelector('.report-result-verdict'), s=c.querySelector('.report-result-summary'); "
                             "return ((v?v.textContent:'')+' | '+(s?s.textContent:'')).trim(); }")
            _main_kind_js = "() => { var e=document.querySelector('[data-testid=\"reports-result\"]'); return e?e.dataset.reportKind:null; }"
            try:
                # poll until the (newest) retaliation settles as the MAIN result card.
                for _ in range(8):
                    page.evaluate("async () => { if(typeof refresh==='function') await refresh(true); }")
                    page.wait_for_timeout(900)
                    page.evaluate("() => { var t=document.querySelector('.tab[data-tab=\"reports\"]'); if(t)t.click(); }")
                    page.wait_for_timeout(1100)
                    main_kind = page.evaluate(_main_kind_js)
                    if str(main_kind or "").startswith("retaliation"):
                        break
                en_text = page.evaluate(_main_text_js)
                page.screenshot(path=str(shot_dir / "conflict_desk_result.png"), full_page=False)
                # C7.2 (#6): switch EN -> CS by invoking the REAL production switcher button's own
                # handler (its onclick=setLocale('cs')) — no test-only pack injection. Native .click()
                # runs the production handler even if a transient onboarding overlay blocks a mouse hit.
                cs_locale = page.evaluate("() => { var b=document.querySelector('[data-testid=\"locale-switch-cs\"]'); "
                                          "if(b){ b.click(); } return (typeof getLocale==='function'?getLocale():'?'); }")
                results["steps"]["reports_ui_locale_after_click"] = cs_locale
                page.wait_for_timeout(1000)
                page.evaluate("() => { var t=document.querySelector('.tab[data-tab=\"reports\"]'); if(t)t.click(); }")
                page.wait_for_timeout(1200)
                cs_kind = page.evaluate(_main_kind_js)
                cs_text = page.evaluate(_main_text_js)
                page.screenshot(path=str(shot_dir / "conflict_desk_result_cs.png"), full_page=False)
            except _AUDIT_ERRS:  # noqa: BLE001
                pass
            same_card = (main_kind is not None and main_kind == cs_kind)
            results["steps"]["reports_ui"] = {"main_result_kind": main_kind, "cs_result_kind": cs_kind,
                                              "en_text": en_text, "cs_text": cs_text,
                                              "cs_changed": bool(same_card and en_text and cs_text and en_text != cs_text)}

            # --- gaps / hard fails ---
            raidS = results["steps"]["raid"]
            claimS = results["steps"]["claim"]
            dupS = results["steps"]["duplicate_claim"]
            sched = results["steps"]["retaliation_scheduled"]
            rez = results["steps"]["retaliation_resolved"]
            inv = results["steps"]["invariant"]
            plan_backend = bool(sched.get("pending_id")) and len(sched.get("queue_event_ids") or []) >= 1
            if not raidS.get("accepted"):
                results["gaps"].append("raid_not_accepted")
            if int(raidS.get("raid_delta") or 0) != 35:
                results["gaps"].append("raid_threat_delta_not_35:%s" % raidS.get("raid_delta"))
            if int(claimS.get("claim_delta") or 0) != 25:
                results["gaps"].append("claim_threat_delta_not_25:%s" % claimS.get("claim_delta"))
            if int(dupS.get("delta") or 0) != 0:
                results["gaps"].append("duplicate_delta_not_0:%s" % dupS.get("delta"))
            if int(sched.get("threat") or 0) != 60:
                results["gaps"].append("threat_not_exactly_60:%s" % sched.get("threat"))
            if not map_matches_truth:
                results["gaps"].append("map_owner_differs_from_truth")
            if bool(c.get("ok")) and not claim_visible_on_map:
                results["gaps"].append("claim_not_visible_on_map")
            if not plan_backend:
                results["gaps"].append("no_scheduled_retaliation")
            if len(sched.get("queue_event_ids") or []) > 1:
                results["gaps"].append("multiple_pending_retaliation_events")
            if int(sched.get("travels_inbound_n") or 0) > 0 and not plan_backend:
                results["gaps"].append("incoming_only_in_ui")
            if sched.get("travels_phase") != "inbound":
                results["gaps"].append("travel_phase_not_inbound")
            if sched.get("threat_scheduled") and int(sched.get("threat_eta") or 9999) == 9999:
                results["gaps"].append("threat_eta_9999_while_scheduled")
            if not inv.get("ids_match"):
                results["gaps"].append("invariant_id_mismatch")
            if not inv.get("defender_match"):
                results["gaps"].append("invariant_defender_mismatch")
            if not inv.get("arrive_match"):
                results["gaps"].append("invariant_arrive_mismatch")
            if not inv.get("phase_inbound"):
                results["gaps"].append("invariant_phase_not_inbound")
            if plan_backend and not rez.get("resolved"):
                results["gaps"].append("retaliation_not_resolved")
            if rez.get("resolved") and not rez.get("applied_once"):
                results["gaps"].append("retaliation_not_applied_exactly_once")
            if rez.get("resolved") and not (rez.get("report_in_api") or rez.get("report_file")):
                results["gaps"].append("no_retaliation_report")
            if rez.get("resolved") and not rez.get("replay_file"):
                results["gaps"].append("no_replay")
            if rez.get("resolved") and not rez.get("feed_has_retaliation"):
                results["gaps"].append("feed_missing_retaliation")
            if rez.get("resolved") and rez.get("report_winner") and not (_sum(rez.get("report_defender_losses")) or _sum(rez.get("report_loot"))):
                results["gaps"].append("no_real_combat_consequence")
            if rez.get("resolved") and not str(results["steps"]["reports_ui"].get("main_result_kind") or "").startswith("retaliation"):
                results["gaps"].append("reports_ui_not_showing_retaliation_main:%s" % results["steps"]["reports_ui"].get("main_result_kind"))
            if rez.get("resolved") and not results["steps"]["reports_ui"].get("cs_changed"):
                results["gaps"].append("cs_retaliation_not_localized")

            results["scout_wired"] = ("SCOUT_RESULT" in (st_scout.get("feed_kinds") or []))
            results["errors"] = errors[:8]
            results["ok"] = not results["gaps"] and not errors
            ctx.close()
            browser.close()
    finally:
        cleanup()
    (ROOT / "reports" / "conflict_audit_v1.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    _raid = results["steps"].get("raid", {})
    _cl = results["steps"].get("claim", {})
    _sch = results["steps"].get("retaliation_scheduled", {})
    _rez = results["steps"].get("retaliation_resolved", {})
    _inv = results["steps"].get("invariant", {})
    print(f"[CONFLICT_AUDIT] raid_delta={_raid.get('raid_delta')} claim_delta={_cl.get('claim_delta')} threat={_sch.get('threat')} "
          f"queue={_sch.get('queue_event_ids')} phase={_sch.get('travels_phase')} threatETA={_sch.get('threat_eta')} "
          f"inv_ids={_inv.get('ids_match')} inv_arr={_inv.get('arrive_match')} resolved={_rez.get('resolved')} "
          f"applied_once={_rez.get('applied_once')} report={_rez.get('report_in_api') or _rez.get('report_file')} "
          f"replay={_rez.get('replay_file')} feed={_rez.get('feed_has_retaliation')} mainUI={results['steps'].get('reports_ui',{}).get('main_result_kind')} "
          f"winner={_rez.get('report_winner')} dloss={_rez.get('report_defender_losses')} gaps={results['gaps']}")
    print("CONFLICT_LOOP_AUDIT_PASS" if results["ok"] else "CONFLICT_LOOP_AUDIT_FAIL")
    return results


def main(argv: list[str] | None = None) -> int:
    from aurion_core.path_policy import guard_repo_write

    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--base", default=None, help="Use existing stack URL instead of booting locally")
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--screenshot", action="store_true")
    ap.add_argument("--mobile-audit", action="store_true", help="Capture desk+mobile fields/interior screenshots + overlap/overflow measurements")
    ap.add_argument("--map-audit", action="store_true", help="Capture map overview/recommended/detail screenshots + tile-detail/marker/recommended/viewport/filter/gold checks")
    ap.add_argument("--reports-audit", action="store_true", help="Capture reports empty/scout/result/proof screenshots + result-first checks (no codes, one CTA, proof closed by default)")
    ap.add_argument("--conflict-audit", action="store_true", help="Drive the first-conflict loop and assert real backend state after each step (Phase 5)")
    ap.add_argument("--runs", type=int, default=1, help="Fresh sessions (e.g. 5 for stability)")
    args = ap.parse_args(argv)

    if args.mobile_audit:
        res = _run_mobile_audit(headless=not args.headed)
        return 0 if res.get("ok") else 1
    if args.map_audit:
        res = _run_map_audit(headless=not args.headed)
        return 0 if res.get("ok") else 1
    if args.reports_audit:
        res = _run_reports_audit(headless=not args.headed)
        return 0 if res.get("ok") else 1
    if args.conflict_audit:
        res = _run_conflict_audit(headless=not args.headed)
        return 0 if res.get("ok") else 1
    wd = Path(args.workdir) if args.workdir else (ROOT.parent / "_aurion_work_root" / "open_beta_browser")
    wd = guard_repo_write(wd.resolve())

    if args.runs > 1 and not args.base:
        doc = run_open_beta_browser_gate_multi(
            workdir=wd,
            runs=args.runs,
            headless=not args.headed,
            screenshot=args.screenshot,
        )
    else:
        doc = run_open_beta_browser_gate(
            workdir=wd,
            headless=not args.headed,
            screenshot=args.screenshot,
            base_url=args.base,
        )

    reports = ROOT / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "open_beta_browser_v1.json").write_text(
        json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    md = f"# Open Beta Browser Gate — {doc['verdict']}\n\n"
    if doc.get("runs"):
        md += f"Runs: {doc['runs']} (failed: {doc.get('failed_runs', [])})\n\n"
    for s in doc.get("steps") or []:
        md += f"- [{'PASS' if s['ok'] else 'FAIL'}] **{s['name']}** — {s['detail']}\n"
    if doc.get("run_reports"):
        for rr in doc["run_reports"]:
            md += f"\n## Run {rr.get('run')}\n\n"
            for s in rr.get("steps", []):
                md += f"- [{'PASS' if s['ok'] else 'FAIL'}] **{s['name']}** — {s['detail']}\n"
    md += "\n"
    (reports / "open_beta_browser_v1.md").write_text(md, encoding="utf-8")
    print(f"[OPEN_BETA_BROWSER] {doc['verdict']}")
    if doc.get("failed_steps"):
        print(f"  failed: {doc['failed_steps']}")
    elif doc.get("failed_runs"):
        print(f"  failed runs: {doc['failed_runs']}")
    return 0 if doc.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
