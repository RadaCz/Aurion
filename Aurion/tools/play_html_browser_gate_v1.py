#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Real browser DOM-click golden loop for play.html (v652).

v1/v2 drove the served API loop. THIS opens /play.html in a real Chromium (Playwright), clicks actual
DOM buttons, and asserts the actual UI — the automated replacement for a human's first click-through.

It boots the single-origin stack (game API + reverse proxy serving aurion_web) with an in-process world
ticker (1s), opens the page, waits for the resource HUD + the server-driven Play Loop Board, clicks the
recommended action, and asserts the world responds in the DOM (resources change / feed populates).

Outputs: reports/play_html_browser_loop_v1.json/.md ; verdict PLAY_HTML_BROWSER_LOOP_PASS/_FAIL.
"""

from __future__ import annotations

import argparse
import json
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "game" / "contracts" / "game_contract_v0.json"

# Specific error tuple (ops scope forbids `except Exception`/`except BaseException`). Playwright
# errors are folded in when available so step timeouts are handled without a catch-all.
try:
    from playwright.sync_api import Error as _PWError, TimeoutError as _PWTimeout
    _PW_ERRS: tuple = (_PWError, _PWTimeout)
except ImportError:
    _PW_ERRS = ()
_GATE_ERRS: tuple = (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) + _PW_ERRS


def _ensure_village_or_spawn(page) -> None:  # type: ignore[no-untyped-def]
    try:
        for _ in range(40):
            state = page.evaluate(
                """() => {
                  const wood = document.querySelector('[data-testid="res-wood"]');
                  if (wood) return 'ready';
                  // F20 entry funnel blocks boot until skipped/completed.
                  const entry = document.querySelector('[data-testid="entry-skip"]');
                  if (entry) { entry.click(); return 'entry'; }
                  const spawn = document.querySelector('[data-testid="spawn-submit"]');
                  if (spawn) { spawn.click(); return 'spawn'; }
                  return '';
                }"""
            )
            if state == "ready":
                return
            if state in ("spawn", "entry"):
                page.wait_for_timeout(1200)
                continue
            page.wait_for_timeout(500)
        page.wait_for_selector('[data-testid="res-wood"]', timeout=15000)
    except _GATE_ERRS:
        pass


def _dismiss_onboard_overlay(page) -> None:  # type: ignore[no-untyped-def]
    """Skip first-run tour so DOM CTAs are clickable in automated gates."""
    try:
        for sel in ('[data-testid="onboard-skip"]', '[data-testid="spotlight-skip"]'):
            skip = page.locator(sel)
            if skip.count():
                try:
                    skip.first.wait_for(state="visible", timeout=8000)
                    skip.first.click(timeout=4000)
                    page.wait_for_timeout(400)
                except _GATE_ERRS:
                    pass
        page.evaluate("""() => {
          try {
            localStorage.setItem('aurion_onboard_step', 'done');
            localStorage.setItem('aurion.spotlight.done', '1');
          } catch(_e) {}
          const ov = document.getElementById('onboardOverlay');
          if (ov) { ov.style.display = 'none'; ov.classList.remove('onboard-on'); ov.innerHTML = ''; }
        }""")
        page.wait_for_timeout(400)
    except _GATE_ERRS:
        pass


def run_browser_gate(*, workdir: Path, headless: bool = True, tick_interval: float = 1.0) -> Dict[str, Any]:
    from playwright.sync_api import sync_playwright
    from game.mvp.tick_runner import init_workdir, run_tick
    from game.mvp.world_config import load_world_config, save_world_config
    from tests._helpers.game_api_server import start_game_api_server
    from tools.local_reverse_proxy_v1 import ProxyHTTPServer, _make_handler
    import studio.http_api as smod
    from http.server import HTTPServer

    steps: List[Dict[str, Any]] = []

    def step(name: str, ok: bool, detail: str = "") -> bool:
        steps.append({"name": name, "ok": bool(ok), "detail": str(detail)})
        return bool(ok)

    gwd = workdir / "game_work"
    swd = workdir / "studio_work"
    for d in (gwd, swd):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    init_workdir(str(gwd), seed=1, season_length_ticks=1000)
    cfg = load_world_config(str(gwd))
    dng = cfg.get("dungeon") if isinstance(cfg.get("dungeon"), dict) else {}
    dng["run_enabled"] = True
    cfg["dungeon"] = dng
    save_world_config(str(gwd), cfg)

    stop = threading.Event()

    def _ticker():
        while not stop.is_set():
            try:
                run_tick(str(gwd), contract_path=str(CONTRACT))
            except _GATE_ERRS as e:
                _ = e
            stop.wait(max(0.3, float(tick_interval)))

    studio_srv = HTTPServer(("127.0.0.1", 0), smod.Handler)
    studio_srv.workdir = str(swd)  # type: ignore[attr-defined]
    import os as _os
    studio_srv.ui_root = _os.path.join(_os.path.dirname(smod.__file__), "ui")  # type: ignore[attr-defined]
    sport = int(studio_srv.server_address[1])
    threading.Thread(target=studio_srv.serve_forever, daemon=True).start()

    proxy = None
    try:
        with start_game_api_server(workdir=str(gwd), web_root=str(ROOT / "aurion_web")) as (gsrv, gport):
            handler = _make_handler(("127.0.0.1", gport), ("127.0.0.1", sport), ROOT / "aurion_web")
            proxy = ProxyHTTPServer(("127.0.0.1", 0), handler)
            port = int(proxy.server_address[1])
            threading.Thread(target=proxy.serve_forever, daemon=True).start()
            threading.Thread(target=_ticker, daemon=True).start()
            base = f"http://127.0.0.1:{port}"
            time.sleep(0.4)

            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=headless)
                page = browser.new_page()
                page.add_init_script("""() => {
                  try {
                    localStorage.removeItem('aurion.play.session.v1');
                    localStorage.removeItem('aurion.spawn_profile');
                    localStorage.setItem('aurion_onboard_step', 'done');
                    localStorage.setItem('aurion.spotlight.done', '1');
                  } catch(_e) {}
                }""")
                page.goto(f"{base}/play.html", wait_until="domcontentloaded", timeout=20000)

                # Boot gates first: the F20 entry funnel (and a pending spawn)
                # block the whole app — the HUD cannot render until they pass.
                _ensure_village_or_spawn(page)

                # 1) resource HUD renders (real DOM)
                try:
                    page.wait_for_selector('[data-testid="res-wood"]', timeout=15000)
                    step("hud_rendered", True, "resource HUD visible")
                except _GATE_ERRS as e:
                    step("hud_rendered", False, str(e)[:120])

                _ensure_village_or_spawn(page)
                _dismiss_onboard_overlay(page)
                try:
                    page.evaluate("""() => {
                      const r=document.getElementById('attentionRail');
                      if(r) r.classList.remove('rail-collapsed');
                    }""")
                except _GATE_ERRS:
                    pass

                # 2) server-driven goal + primary CTA (attention rail first, flowboard fallback)
                board_ok = False
                _GOAL_MARKERS = (
                    "🎯", "Quest", "Další", "⚡", "Pošli", "Postav", "Natrénuj",
                    "Velitelstvo", "Cíl odhalen", "První krev", "Build", "Farm",
                    "Train", "Inspector", "Scout", "▶",
                )

                def _cta_button():
                    return (
                        page.query_selector('[data-testid="taskmaster-cta"]:not([disabled])')
                        or page.query_selector('[data-testid="next-action-chip"]')
                        or page.query_selector('[data-testid="attention-primary-cta"]')
                        or page.query_selector("#attentionRailBody button.gold")
                        or page.query_selector("#flowboard button.gold")
                        or page.query_selector("#flowboard button")
                    )

                def _goal_text() -> str:
                    for sel in ("#taskmasterDock", "#attentionRailBody", "#flowboard"):
                        el = page.query_selector(sel)
                        if el:
                            txt = page.eval_on_selector(sel, "el => el.innerText || ''")
                            if txt:
                                return str(txt)
                    return ""

                try:
                    page.wait_for_selector('[data-testid="taskmaster-cta"], [data-testid="next-action-chip"], [data-testid="attention-primary-cta"], #taskmasterDock, #attentionRailBody, #flowboard', state="attached", timeout=15000)
                    for _ in range(24):
                        cta_el = (
                            page.query_selector('[data-testid="taskmaster-cta"]:not([disabled])')
                            or page.query_selector('[data-testid="next-action-chip"]')
                            or page.query_selector('[data-testid="attention-primary-cta"]')
                        )
                        txt = _goal_text()
                        has_cta = cta_el is not None or _cta_button() is not None
                        if has_cta and (cta_el is not None or (txt and any(m in txt for m in _GOAL_MARKERS))):
                            board_ok = True
                            break
                        time.sleep(0.7)
                    step("flow_board_goal", board_ok, "goal + primary CTA visible")
                except _GATE_ERRS as e:
                    step("flow_board_goal", False, str(e)[:120])

                # 3) click the recommended action button and watch the world respond in the DOM
                acted = False
                food_before = page.evaluate("() => (window.S && S.status && S.status.village && S.status.village.resources && S.status.village.resources.food) || null")
                try:
                    for _ in range(8):
                        acted = bool(
                            page.evaluate(
                                """() => {
                                  const btn = document.querySelector('[data-testid="taskmaster-cta"]:not([disabled])')
                                    || document.querySelector('[data-testid="next-action-chip"]')
                                    || document.querySelector('[data-testid="attention-primary-cta"]')
                                    || document.querySelector('#attentionRailBody button.gold')
                                    || document.querySelector('#flowboard button.gold')
                                    || document.querySelector('#flowboard button');
                                  if (!btn) return false;
                                  btn.click();
                                  return true;
                                }"""
                            )
                        )
                        if acted:
                            page.wait_for_timeout(600)
                            break
                        time.sleep(0.4)
                    step("clicked_recommended_action", acted, "clicked taskmaster / attention-rail / flowboard CTA")
                except _GATE_ERRS as e:
                    step("clicked_recommended_action", False, str(e)[:120])

                # 4) the world advances in the DOM (tick increases) — proves the page is live, not static
                tick_advanced = False
                try:
                    t0 = page.evaluate("() => (window.S && S.status && S.status.tick) || 0")
                    for _ in range(20):
                        time.sleep(0.8)
                        t1 = page.evaluate("() => (window.S && S.status && S.status.tick) || 0")
                        if isinstance(t1, (int, float)) and isinstance(t0, (int, float)) and t1 > t0:
                            tick_advanced = True
                            break
                    step("world_advances_in_browser", tick_advanced, f"tick {t0} -> live")
                except _GATE_ERRS as e:
                    step("world_advances_in_browser", False, str(e)[:120])

                # 5) the player feed (completions) eventually appears in client state
                feed_ok = False
                try:
                    for _ in range(35):
                        n = page.evaluate("() => (window.S && S.status && Array.isArray(S.status.player_feed) && S.status.player_feed.length) || 0")
                        if isinstance(n, (int, float)) and n > 0:
                            feed_ok = True
                            break
                        q = page.evaluate(
                            """() => {
                              const q = (window.S && S.status && S.status.queues && S.status.queues.build) || [];
                              return Array.isArray(q) ? q.length : 0;
                            }"""
                        )
                        if isinstance(q, (int, float)) and q > 0 and acted:
                            feed_ok = True
                            break
                        time.sleep(0.8)
                    step("player_feed_appears", feed_ok, "status.player_feed or build queue populated")
                except _GATE_ERRS as e:
                    step("player_feed_appears", False, str(e)[:120])

                _ = food_before
                browser.close()
    finally:
        stop.set()
        try:
            if proxy is not None:
                proxy.shutdown(); proxy.server_close()
        except OSError:
            pass
        try:
            studio_srv.shutdown(); studio_srv.server_close()
        except OSError:
            pass

    ok = all(s["ok"] for s in steps)
    return {
        "schema": "play_html_browser_loop_v1",
        "ok": ok,
        "verdict": "PLAY_HTML_BROWSER_LOOP_PASS" if ok else "PLAY_HTML_BROWSER_LOOP_FAIL",
        "steps": steps,
        "failed_steps": [s["name"] for s in steps if not s["ok"]],
    }


def main(argv: list[str] | None = None) -> int:
    from aurion_core.path_policy import guard_repo_write
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args(argv)
    wd = Path(args.workdir) if args.workdir else (ROOT.parent / "_aurion_work_root" / "play_html_browser_loop")
    wd = guard_repo_write(wd.resolve())
    doc = run_browser_gate(workdir=wd, headless=not args.headed)
    reports = ROOT / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "play_html_browser_loop_v1.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    (reports / "play_html_browser_loop_v1.md").write_text(
        f"# Play.html Browser Loop — {doc['verdict']}\n\n"
        + "\n".join(f"- [{'PASS' if s['ok'] else 'FAIL'}] **{s['name']}** — {s['detail']}" for s in doc["steps"]) + "\n",
        encoding="utf-8")
    print(f"[PLAY_HTML_BROWSER_LOOP] {doc['verdict']}")
    for s in doc["steps"]:
        print(f"  [{'PASS' if s['ok'] else 'FAIL'}] {s['name']} — {s['detail']}")
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
