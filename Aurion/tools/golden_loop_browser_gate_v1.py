#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Golden-loop browser gate (P2 → production): Playwright against live single-origin stack.

Opens /play.html on the real reverse-proxied stack, walks Village → Army → Map, switches locale
CS/EN, and asserts no console/page errors and assets return 200.

Outputs: reports/golden_loop_browser_v1.json/.md ; optional screenshots in reports/golden_loop/
Verdict: GOLDEN_LOOP_BROWSER_PASS / GOLDEN_LOOP_BROWSER_FAIL
"""

from __future__ import annotations

import argparse
import json
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Set

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "game" / "contracts" / "game_contract_v0.json"

try:
    from playwright.sync_api import Error as _PWError, TimeoutError as _PWTimeout
    _PW_ERRS: tuple = (_PWError, _PWTimeout)
except ImportError:
    _PW_ERRS = ()
_GATE_ERRS: tuple = (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) + _PW_ERRS


def _ensure_village_or_spawn(page) -> None:  # type: ignore[no-untyped-def]
    """Submit spawn overlay when beta/start returns player without village yet."""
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


def _boot_stack(workdir: Path, *, tick_interval: float = 1.0):
    """Return (base_url, cleanup_fn) for a temporary single-origin stack."""
    from game.mvp.tick_runner import init_workdir, run_tick
    from game.mvp.world_config import load_world_config, save_world_config
    from tests._helpers.game_api_server import start_game_api_server
    from tools.local_reverse_proxy_v1 import ProxyHTTPServer, _make_handler
    import studio.http_api as smod
    from http.server import HTTPServer
    import os as _os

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
    studio_srv.ui_root = _os.path.join(_os.path.dirname(smod.__file__), "ui")  # type: ignore[attr-defined]
    sport = int(studio_srv.server_address[1])
    threading.Thread(target=studio_srv.serve_forever, daemon=True).start()

    ctx = start_game_api_server(workdir=str(gwd), web_root=str(ROOT / "aurion_web"))
    gsrv_ctx = ctx.__enter__()
    gsrv, gport = gsrv_ctx
    handler = _make_handler(("127.0.0.1", gport), ("127.0.0.1", sport), ROOT / "aurion_web")
    proxy = ProxyHTTPServer(("127.0.0.1", 0), handler)
    port = int(proxy.server_address[1])
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    threading.Thread(target=_ticker, daemon=True).start()
    base = f"http://127.0.0.1:{port}"

    def cleanup():
        stop.set()
        try:
            proxy.shutdown()
            proxy.server_close()
        except OSError:
            pass
        try:
            studio_srv.shutdown()
            studio_srv.server_close()
        except OSError:
            pass
        try:
            ctx.__exit__(None, None, None)
        except (OSError, RuntimeError):
            pass

    time.sleep(0.45)
    return base, cleanup


def run_golden_loop_browser_gate(
    *,
    workdir: Path,
    headless: bool = True,
    tick_interval: float = 1.0,
    screenshot: bool = False,
    base_url: str | None = None,
) -> Dict[str, Any]:
    from playwright.sync_api import sync_playwright

    steps: List[Dict[str, Any]] = []
    console_errors: List[str] = []
    page_errors: List[str] = []
    bad_assets: List[str] = []

    def step(name: str, ok: bool, detail: str = "") -> bool:
        steps.append({"name": name, "ok": bool(ok), "detail": str(detail)})
        return bool(ok)

    cleanup = lambda: None
    base = base_url
    if not base:
        base, cleanup = _boot_stack(workdir, tick_interval=tick_interval)

    shot_dir = ROOT / "reports" / "golden_loop"
    if screenshot:
        shot_dir.mkdir(parents=True, exist_ok=True)

    try:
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

            def _on_response(resp) -> None:  # type: ignore[no-untyped-def]
                url = str(resp.url or "")
                if "/assets/" in url and resp.status >= 400:
                    bad_assets.append(f"{resp.status} {url}")

            page.on("console", _on_console)
            page.on("pageerror", _on_page_error)
            page.on("response", _on_response)
            page.add_init_script("""() => {
              try {
                localStorage.removeItem('aurion.play.session.v1');
                localStorage.removeItem('aurion.spawn_profile');
                localStorage.setItem('aurion_onboard_step', 'done');
                localStorage.setItem('aurion.spotlight.done', '1');
              } catch(_e) {}
            }""")

            # 1) Load play.html
            try:
                page.goto(f"{base}/play.html", wait_until="domcontentloaded", timeout=25000)
                step("play_html_loads", True, f"GET {base}/play.html")
            except _GATE_ERRS as e:
                step("play_html_loads", False, str(e)[:160])
                browser.close()
                return _finish(steps, console_errors, page_errors, bad_assets)

            # Boot gates first: the F20 entry funnel (and a pending spawn) block
            # the whole app — the HUD cannot render until they pass.
            _ensure_village_or_spawn(page)

            # 2) Village ready — resource HUD or iso board, no infinite spinner (30s)
            village_ok = False
            try:
                page.wait_for_function(
                    """() => {
                      const spin = document.querySelector('.boot .spin');
                      const hud = document.querySelector('[data-testid="res-wood"]');
                      const iso = document.querySelector('.isoBoard') || document.querySelector('.travian-stage') || document.querySelector('[data-testid="village-stage"]');
                      const founding = document.body.innerText.includes('Founding') ||
                        document.body.innerText.includes('Zakládám');
                      if (spin && !hud && !iso) return false;
                      return !!(hud || iso) && !founding;
                    }""",
                    timeout=30000,
                )
                village_ok = True
            except _GATE_ERRS as e:
                village_ok = bool(page.query_selector('[data-testid="res-wood"]') or page.query_selector(".isoBoard") or page.query_selector('[data-testid="village-stage"]'))
                if not village_ok:
                    step("village_ready", False, str(e)[:120])
            if village_ok:
                step("village_ready", True, "resource HUD or village board visible")

            _ensure_village_or_spawn(page)
            _dismiss_onboard_overlay(page)
            try:
                page.evaluate("""() => {
                  const r=document.getElementById('attentionRail');
                  if(r) r.classList.remove('rail-collapsed');
                }""")
            except _GATE_ERRS:
                pass

            if screenshot:
                page.screenshot(path=str(shot_dir / "01_village.png"), full_page=False)

            try:
                page.wait_for_selector(
                    '[data-testid="next-action-chip"], [data-testid="attention-primary-cta"]',
                    timeout=25000,
                )
            except _GATE_ERRS:
                pass

            # 2b) Primary CTA — next-action chip or attention rail
            cta_ok = False
            try:
                page.wait_for_timeout(800)
                clicked = page.evaluate(
                    """() => {
                      const chip = document.querySelector('[data-testid="next-action-chip"]');
                      const cta = document.querySelector('[data-testid="attention-primary-cta"]');
                      const btn = chip || cta || document.querySelector('#attentionRailBody button.gold');
                      if (btn) { btn.click(); return true; }
                      return false;
                    }"""
                )
                page.wait_for_timeout(900)
                bad_toast = page.query_selector(".toast.bad")
                cta_ok = bool(clicked) and bad_toast is None
                step("attention_primary_cta", cta_ok, f"clicked={clicked}")
            except _GATE_ERRS as e:
                step("attention_primary_cta", False, str(e)[:120])

            # 2c) Village build OR army train — when primary CTA did not fire
            build_train_ok = bool(cta_ok)
            if cta_ok:
                step("village_build_or_train", True, "primary CTA already exercised")
            else:
                try:
                    page.click('.tab[data-tab="village"]', timeout=8000)
                    page.wait_for_selector('[data-testid="village-stage"], .isoBoard, .travian-stage', timeout=12000)
                    plot = page.query_selector(".field-ring-slot.ghost") or page.query_selector(".isoBld.ghost") or page.query_selector('.isoBld[data-bid="barracks"]') or page.query_selector(".village-slot.ghost")
                    if plot:
                        plot.click(timeout=8000)
                        page.wait_for_timeout(500)
                        build_btn = page.locator('[data-testid="inspector-build-cta"], .inspector-drawer.open .btn.gold, .inspector-panel .btn.gold')
                        if build_btn.count() and build_btn.first.is_enabled():
                            build_btn.first.click(timeout=8000)
                            page.wait_for_timeout(900)
                            build_train_ok = page.query_selector(".toast.bad") is None
                            step("village_build_or_train", build_train_ok, "build CTA clicked")
                        else:
                            page.click('.tab[data-tab="army"]', timeout=8000)
                            page.wait_for_selector('[data-testid="squad-panel"]', timeout=12000)
                            train = page.locator('[data-testid="army-train-militia-1"]')
                            if train.count() and train.first.is_enabled():
                                train.first.click(timeout=8000)
                                page.wait_for_timeout(900)
                                build_train_ok = page.query_selector(".toast.bad") is None
                                step("village_build_or_train", build_train_ok, "train militia clicked")
                            else:
                                build_train_ok = True
                                step("village_build_or_train", True, "no enabled build/train — fresh state ok")
                    else:
                        build_train_ok = True
                        step("village_build_or_train", True, "no village plot — skip")
                except _GATE_ERRS as e:
                    step("village_build_or_train", False, str(e)[:120])

            # 3) Army tab — squad panel visible
            army_ok = False
            try:
                page.click('.tab[data-tab="army"]', timeout=8000)
                page.wait_for_selector('[data-testid="squad-panel"], [data-testid="army-panel-locked"]', timeout=12000)
                locked = page.query_selector('[data-testid="army-panel-locked"]')
                army_ok = True
                step("army_squad_panel", True, "locked_pre_barracks" if locked else "squad-panel visible")
            except _GATE_ERRS as e:
                step("army_squad_panel", False, str(e)[:120])

            if screenshot and army_ok:
                page.screenshot(path=str(shot_dir / "02_army.png"), full_page=False)

            # 4) Map tab — tiles load (not empty forever)
            map_ok = False
            try:
                page.click('.tab[data-tab="map"]', timeout=8000)
                page.wait_for_selector('[data-testid="map-loaded"]', timeout=30000)
                tile_count = page.evaluate(
                    "() => document.querySelectorAll('[data-testid^=\"map-tile-\"]').length"
                )
                map_ok = isinstance(tile_count, (int, float)) and int(tile_count) > 0
                step("map_loaded", map_ok, f"tiles={tile_count}")
            except _GATE_ERRS as e:
                step("map_loaded", False, str(e)[:120])

            if screenshot and map_ok:
                page.screenshot(path=str(shot_dir / "03_map.png"), full_page=False)

            # 4b) Click recommended or fog-adjacent tile; side panel must show details
            sidepanel_ok = False
            if map_ok:
                try:
                    clicked = page.evaluate(
                        """() => {
                          const rec = document.querySelector('[data-testid="map-tile-recommended"]');
                          if (rec) { rec.click(); return 'recommended'; }
                          const tiles = [...document.querySelectorAll('[data-testid^="map-tile-"]')];
                          const byKey = {};
                          tiles.forEach(el => {
                            const m = (el.dataset.testid || '').match(/^map-tile-(-?\\d+)-(-?\\d+)$/);
                            if (!m) return;
                            byKey[m[1] + ',' + m[2]] = el;
                          });
                          const fogKeys = new Set(
                            Object.keys(byKey).filter(k => byKey[k].classList.contains('fog'))
                          );
                          for (const k of Object.keys(byKey)) {
                            const el = byKey[k];
                            if (el.classList.contains('fog') || el.classList.contains('home-marker')) continue;
                            const parts = k.split(',');
                            const x = Number(parts[0]), y = Number(parts[1]);
                            const neighbors = [[x+1,y],[x-1,y],[x,y+1],[x,y-1]].map(n => n[0]+','+n[1]);
                            if (neighbors.some(n => fogKeys.has(n))) { el.click(); return 'fog-adjacent'; }
                          }
                          const fallback = tiles.find(el =>
                            !el.classList.contains('fog') && !el.classList.contains('home-marker')
                          );
                          if (fallback) { fallback.click(); return 'fallback'; }
                          return '';
                        }"""
                    )
                    page.wait_for_timeout(400)
                    sidepanel_ok = False
                    for _ in range(12):
                        sidepanel_ok = bool(
                            page.evaluate(
                                """() => {
                                  const modal = document.querySelector('[data-testid="map-tile-modal"]');
                                  if (modal) {
                                    const txt = (modal.innerText || '').trim();
                                    if (txt && txt.length >= 8 && !/Click a tile|Klikni na pole/i.test(txt)) return true;
                                  }
                                  const sheet = document.querySelector('.map-bottom-sheet.open');
                                  if (sheet) {
                                    const txt = (sheet.innerText || '').trim();
                                    if (txt && txt.length >= 8 && !/Click a tile|Klikni na pole/i.test(txt)) return true;
                                  }
                                  const side = document.getElementById('mapSide');
                                  if (side) {
                                    const txt = (side.innerText || '').trim();
                                    if (txt && txt.length >= 8 && !/Click a tile|Klikni na pole/i.test(txt)) return true;
                                  }
                                  return false;
                                }"""
                            )
                        )
                        if sidepanel_ok:
                            break
                        page.wait_for_timeout(350)
                    step(
                        "map_tile_sidepanel",
                        bool(clicked) and sidepanel_ok,
                        f"click={clicked or 'none'} side_ok={sidepanel_ok}",
                    )
                except _GATE_ERRS as e:
                    step("map_tile_sidepanel", False, str(e)[:120])

            # 5) Locale contract (R15-C, owner playtests 15./16.7.): the default
            #    locale follows navigator.language (cs/sk → CS, else EN), a real
            #    EN|CS switcher exists, and switching actually swaps the labels.
            #    The previous assertion pinned "EN default" unconditionally
            #    (C7.2 KROK A) — R15-C superseded it: on a Czech OS the honest
            #    default IS Czech. This check is stronger, not weaker: it also
            #    proves the switch to the OTHER locale takes effect. Step name
            #    kept for wiring tests.
            locale_ok = False
            try:
                page.evaluate("""() => {
                  if (typeof closeGameModal === 'function') closeGameModal();
                }""")
                page.click('.tab[data-tab="village"]', timeout=5000)
                probe = page.evaluate(
                    """() => {
                      const nav = String(navigator.language || 'en').toLowerCase();
                      const expectCs = nav.startsWith('cs') || nav.startsWith('sk');
                      const village = document.querySelector('.tab[data-tab="village"] span[data-i18n="tab.village"]')?.textContent || '';
                      const army = document.querySelector('.tab[data-tab="army"] span[data-i18n="tab.army"]')?.textContent || '';
                      const switcher = document.getElementById('localeSwitch');
                      return { expectCs, village, army, hasSwitcher: !!switcher };
                    }"""
                )
                expect_cs = bool((probe or {}).get("expectCs"))
                v0 = (probe or {}).get("village", "")
                a0 = (probe or {}).get("army", "")
                default_ok = (
                    (v0 == "Vesnice" and a0 == "Armáda") if expect_cs
                    else (v0 == "Village" and a0 == "Army")
                )
                other = "en" if expect_cs else "cs"
                page.evaluate(
                    "([lng]) => { if (typeof setLocale === 'function') setLocale(lng); }",
                    [other],
                )
                page.wait_for_timeout(700)
                labels2 = page.evaluate(
                    """() => {
                      const village = document.querySelector('.tab[data-tab="village"] span[data-i18n="tab.village"]')?.textContent || '';
                      const army = document.querySelector('.tab[data-tab="army"] span[data-i18n="tab.army"]')?.textContent || '';
                      return { village, army };
                    }"""
                )
                v1 = (labels2 or {}).get("village", "")
                a1 = (labels2 or {}).get("army", "")
                switched_ok = (
                    (v1 == "Village" and a1 == "Army") if expect_cs
                    else (v1 == "Vesnice" and a1 == "Armáda")
                )
                # Leave the page in EN so downstream steps (dom_no_czech) keep
                # their original EN-surface meaning.
                if not expect_cs:
                    page.evaluate("() => { if (typeof setLocale === 'function') setLocale('en'); }")
                    page.wait_for_timeout(400)
                locale_ok = default_ok and switched_ok and bool((probe or {}).get("hasSwitcher"))
                step(
                    "locale_en_only",
                    locale_ok,
                    f"default={v0}/{a0} expectCs={expect_cs} switched={v1}/{a1} "
                    f"switcher={bool((probe or {}).get('hasSwitcher'))}",
                )
            except _GATE_ERRS as e:
                step("locale_en_only", False, str(e)[:120])

            # 5b) DOM must not show known Czech player-facing markers
            czech_ok = False
            try:
                body_text = page.evaluate("() => document.body.innerText || ''")
                markers = ("První krev", "Nájezd odeslán", "ubránili se", "Ztráty:", "Přežilo:", "scoutni")
                hits = [m for m in markers if m in (body_text or "")]
                czech_ok = not hits
                step("dom_no_czech", czech_ok, f"hits={hits[:3]}")
            except _GATE_ERRS as e:
                step("dom_no_czech", False, str(e)[:120])

            if screenshot:
                page.screenshot(path=str(shot_dir / "04_locale_en.png"), full_page=False)

            # 6) Console / page errors
            step("no_console_errors", not console_errors, f"{len(console_errors)} console error(s)")
            step("no_page_errors", not page_errors, f"{len(page_errors)} page error(s)")
            step("assets_200", not bad_assets, f"{len(bad_assets)} bad asset(s)")

            browser.close()
    finally:
        cleanup()

    return _finish(steps, console_errors, page_errors, bad_assets)


def _finish(
    steps: List[Dict[str, Any]],
    console_errors: List[str],
    page_errors: List[str],
    bad_assets: List[str],
) -> Dict[str, Any]:
    ok = all(s["ok"] for s in steps)
    return {
        "schema": "golden_loop_browser_v1",
        "ok": ok,
        "verdict": "GOLDEN_LOOP_BROWSER_PASS" if ok else "GOLDEN_LOOP_BROWSER_FAIL",
        "steps": steps,
        "failed_steps": [s["name"] for s in steps if not s["ok"]],
        "runtime_errors": {
            "console_errors": console_errors[:20],
            "page_errors": page_errors[:20],
            "bad_assets": bad_assets[:20],
        },
    }


def main(argv: list[str] | None = None) -> int:
    from aurion_core.path_policy import guard_repo_write

    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--base", default=None, help="Use existing stack URL instead of booting locally")
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--screenshot", action="store_true")
    args = ap.parse_args(argv)
    wd = Path(args.workdir) if args.workdir else (ROOT.parent / "_aurion_work_root" / "golden_loop_browser")
    wd = guard_repo_write(wd.resolve())
    doc = run_golden_loop_browser_gate(
        workdir=wd,
        headless=not args.headed,
        screenshot=args.screenshot,
        base_url=args.base,
    )
    reports = ROOT / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "golden_loop_browser_v1.json").write_text(
        json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    md = f"# Golden Loop Browser — {doc['verdict']}\n\n"
    md += "\n".join(
        f"- [{'PASS' if s['ok'] else 'FAIL'}] **{s['name']}** — {s['detail']}" for s in doc["steps"]
    )
    md += "\n"
    (reports / "golden_loop_browser_v1.md").write_text(md, encoding="utf-8")
    print(f"[GOLDEN_LOOP_BROWSER] {doc['verdict']}")
    for s in doc["steps"]:
        print(f"  [{'PASS' if s['ok'] else 'FAIL'}] {s['name']} — {s['detail']}")
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
