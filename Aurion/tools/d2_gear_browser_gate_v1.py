#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""D2 hero-gear player-loop browser gate (real Chromium, real DOM clicks).

Proves the complete visible gear loop on a FRESH deterministic world where
every asset was earned through production commands (no reward seeding):

  dungeon drops -> Army stash -> compare -> Equip (click) -> keyed raid shows
  "Gear: +N% damage" in the dungeon report feed -> Unequip (click) removes it
  -> Salvage (click) burns once and mints shards once -> Craft (click)
  consumes shards once and creates one item -> Equip the crafted item.

Also verifies three viewports (1280x800 / 390x844 / 360x800) render the panel
without clipped controls and that the browser console stays error-free.

Outputs: reports/d2_gear/d2_gear_browser_v1.json + .md + step screenshots.
Verdict: D2_GEAR_BROWSER_PASS / D2_GEAR_BROWSER_FAIL.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import shutil
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "game" / "contracts" / "game_contract_v0.json"
PID = "p1"
# Deterministic seed-1 tier-1 dungeons whose first-clear drop is UNCOMMON for p1
# (drop identity = gear_shard_seed_v1|1|x|y|p1 — content contract, precomputable).
GRIND_POIS = [(-18, -3), (-15, -4), (-15, 13), (-14, -12), (-13, -14), (-9, 11),
              (-5, 7), (-2, 12), (-1, 6), (2, 19), (3, 4), (4, 4)]
FIRST_POI = (6, 0)          # the demo drop the player keeps in the stash
GEAR_RAID_POI = (-6, -1)    # cleared WITH gear equipped (report shows the bonus)
NOGEAR_RAID_POI = (8, -13)  # cleared with NO gear (report shows no bonus)
GATE_MARKER = ".aurion_d2_gear_gate"

try:
    from playwright.sync_api import Error as _PWError, TimeoutError as _PWTimeout
    _PW_ERRS: tuple = (_PWError, _PWTimeout)
except ImportError:
    _PW_ERRS = ()
_GATE_ERRS: tuple = (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) + _PW_ERRS


def _rj(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _reset_gate_workdir(wd: Path) -> None:
    """Delete only a marker-owned workspace below the OS temp directory."""
    target = wd.resolve()
    temp_root = Path(tempfile.gettempdir()).resolve()
    if temp_root != target and temp_root not in target.parents:
        raise AssertionError(f"unsafe D2 gate workdir: {target}")
    if target.exists():
        marker = target / GATE_MARKER
        if not marker.exists():
            raise AssertionError(f"refusing unmarked D2 gate workdir: {target}")
        shutil.rmtree(target)
    target.mkdir(parents=True)
    (target / GATE_MARKER).write_text("d2_gear_browser_gate_v1\n", encoding="utf-8")


def prepare_world(wd: Path) -> str:
    """Production-command world prep: register/hero/barracks/train, clear 13
    dungeons, salvage 12 uncommon drops (12 rare shards), keep the first sword."""
    from game.client_writer import write_command
    from game.mvp.tick_runner import init_workdir, run_tick

    def tick(n: int = 1) -> None:
        for _ in range(int(n)):
            run_tick(str(wd), contract_path=str(CONTRACT))

    _reset_gate_workdir(wd)
    init_workdir(str(wd), seed=1, season_length_ticks=2000)
    (wd / "world_config.json").write_text(canonical_dumps(
        {"schema": "world_config_v1", "dungeon": {"run_enabled": True}})
        + "\n", encoding="utf-8")
    write_command(str(wd), PID, "REGISTER",
                  {"nickname": "Commander", "village_name": "Aurion", "x": 0, "y": 0},
                  client_request_id="reg")
    write_command(str(wd), PID, "HERO_CREATE", {}, client_request_id="hero")
    tick(1)
    v = _rj(wd / "villages.json")
    vid = next(k for k, x in v["villages"].items() if x.get("owner_id") == PID)

    for _ in range(30):
        r = _rj(wd / "villages.json")["villages"][vid]["resources"]
        if r.get("wood", 0) >= 4 and r.get("clay", 0) >= 4 and r.get("iron", 0) >= 3 and r.get("food", 0) >= 2:
            break
        tick(1)
    write_command(str(wd), PID, "VILLAGE_BUILD_START",
                  {"village_id": vid, "building": "barracks"}, client_request_id="bar")
    tick(6)
    assert int(_rj(wd / "villages.json")["villages"][vid]["buildings"].get("barracks") or 0) >= 1

    for i in range(4):
        write_command(str(wd), PID, "TRAIN",
                      {"village_id": vid, "unit": "militia", "count": 10},
                      client_request_id=f"train_{i}")
    tick(4)

    def clear(x: int, y: int, tag: str) -> None:
        for i in range(1, 6):
            troops = _rj(wd / "villages.json")["villages"][vid]["troops"]
            have = int(troops.get("militia") or 0)
            assert have >= 14, (x, y, have)
            write_command(str(wd), PID, "DUNGEON_RAID",
                          {"x": x, "y": y, "troops": {"militia": have},
                           "choice": "hold", "from_village_id": vid},
                          client_request_id=f"{tag}_{i}")
            tick(1)
            runs = _rj(wd / "dungeon_runs.json")["runs"]
            if runs.get(f"run_{PID}_{x}_{y}", {}).get("status") == "CLEARED":
                return
        raise AssertionError(f"dungeon not cleared: {x},{y}")

    clear(*FIRST_POI, tag="first")
    for (x, y) in GRIND_POIS:
        clear(x, y, tag=f"grind_{x}_{y}")
        inv = _rj(wd / "inventory.json")
        drop = [i for i in inv["items"] if i.get("type") == "equipment"
                and isinstance(i.get("source"), dict)
                and i["source"].get("x") == x and i["source"].get("y") == y]
        assert len(drop) == 1, (x, y)
        write_command(str(wd), PID, "SALVAGE_ITEM",
                      {"hero_id": f"hero_{PID}", "item_id": drop[0]["item_id"]},
                      client_request_id=f"salv_{x}_{y}")
        tick(1)

    hero = [h for h in _rj(wd / "heroes.json")["items"] if h["hero_id"] == f"hero_{PID}"][0]
    assert int((hero.get("rarity_shards") or {}).get("rare_shard") or 0) == 12
    stash = [i for i in _rj(wd / "inventory.json")["items"] if i.get("type") == "equipment"]
    assert len(stash) == 1 and stash[0]["key"] == "sword_uncommon"
    return vid


def run_gate(*, out_dir: Path, headless: bool = True,
             workdir: Optional[Path] = None) -> Dict[str, Any]:
    from playwright.sync_api import sync_playwright
    from tests._helpers.game_api_server import start_game_api_server

    guard_repo_write(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    steps: List[Dict[str, Any]] = []
    console_errors: List[str] = []

    def step(name: str, ok: bool, detail: str = "") -> bool:
        steps.append({"name": name, "ok": bool(ok), "detail": str(detail)[:300]})
        return bool(ok)

    root = workdir or Path(tempfile.mkdtemp(prefix="d2_gear_gate_"))
    viewports = ((1280, 800, "desktop1280"), (390, 844, "mobile390"), (360, 800, "mobile360"))
    env_keys = ("AURION_DISABLE_RATE_LIMIT", "AURION_WEB_CORS_ORIGINS")
    old_env = {k: os.environ.get(k) for k in env_keys}
    os.environ["AURION_DISABLE_RATE_LIMIT"] = "1"
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=headless)
            try:
                for width, height, tag in viewports:
                    wd = root / tag
                    vid = prepare_world(wd)
                    step(f"{tag}_world_prepared_via_production_commands", True,
                         f"village {vid}; 13 clears; 12 salvages -> 12 rare shards")
                    with start_game_api_server(workdir=str(wd), web_root=str(ROOT / "aurion_web")) as (_srv, port):
                        base = f"http://127.0.0.1:{port}"
                        os.environ["AURION_WEB_CORS_ORIGINS"] = f"{base},http://localhost:{port}"
                        stop = threading.Event()

                        def _ticker() -> None:
                            from game.mvp.tick_runner import run_tick
                            while not stop.is_set():
                                try:
                                    run_tick(str(wd), contract_path=str(CONTRACT))
                                except _GATE_ERRS:
                                    pass
                                stop.wait(1.0)

                        ticker = threading.Thread(target=_ticker, daemon=True)
                        ticker.start()
                        try:
                            _run_viewport(
                                browser, base=base, wd=wd, out_dir=out_dir,
                                steps=steps, step=step, console_errors=console_errors,
                                width=width, height=height, tag=tag,
                            )
                        finally:
                            stop.set()
                            ticker.join(timeout=5)
            finally:
                browser.close()
    finally:
        for key, value in old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    ok = all(s["ok"] for s in steps) and not console_errors
    verdict = "D2_GEAR_BROWSER_PASS" if ok else "D2_GEAR_BROWSER_FAIL"
    result = {"schema": "d2_gear_browser_v1", "verdict": verdict,
              "steps": steps, "console_errors": console_errors[:20]}
    (out_dir / "d2_gear_browser_v1.json").write_text(
        canonical_dumps(result) + "\n", encoding="utf-8")
    lines = [f"# D2 gear browser gate — {verdict}", ""]
    for s in steps:
        lines.append(f"- {'PASS' if s['ok'] else 'FAIL'} `{s['name']}` {s['detail']}")
    if console_errors:
        lines.append("")
        lines.append("## console errors")
        lines.extend(f"- {e}" for e in console_errors[:20])
    (out_dir / "d2_gear_browser_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return result


def _new_page(browser, *, width: int, height: int, base: str,
              console_errors: List[str], session: Dict[str, Any]):  # type: ignore[no-untyped-def]
    page = browser.new_page(viewport={"width": width, "height": height})
    page.on("console", lambda m: console_errors.append(f"{m.type}: {m.text}"[:200])
            if m.type == "error" else None)
    page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"[:200]))
    page.on("dialog", lambda dialog: dialog.accept())
    # Establish the real origin before writing localStorage; add_init_script is
    # too early on a blank page and some Chromium builds discard that storage.
    page.goto(f"{base}/api/health", wait_until="domcontentloaded", timeout=30000)
    page.evaluate("""session => {
      localStorage.setItem('aurion.play.session.v1', JSON.stringify(session));
      localStorage.setItem('aurion_onboard_step','done');
      localStorage.setItem('aurion.spotlight.done','1');
    }""", session)
    page.goto(f"{base}/play.html", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(2200)
    page.evaluate("""() => {
      const skip=[...document.querySelectorAll('button')].find(b=>/skip tutorial|p\\u0159esko\\u010dit/i.test(b.textContent||''));
      if(skip) skip.click();
      const ov=document.getElementById('onboardOverlay');
      if(ov){ ov.style.display='none'; ov.innerHTML=''; }
    }""")
    return page


def _army(page) -> None:  # type: ignore[no-untyped-def]
    page.evaluate("() => switchTab('army')")
    page.wait_for_selector('[data-testid="hero-gear-panel"]', timeout=15000)
    page.evaluate("""() => {
      const p=document.querySelector('[data-testid="hero-gear-panel"]');
      if(p) p.scrollIntoView({block:'start'});
    }""")
    page.wait_for_timeout(400)


def _panel_state(page) -> Dict[str, Any]:  # type: ignore[no-untyped-def]
    return page.evaluate("""() => {
      const st=window.S&&S.status||{};
      const inv=st.inventory||{};
      return {
        bonus:(st.gear_combat||{}).damage_bonus_pct||0,
        equipped:Object.keys(inv.equipped||{}),
        weapon:(inv.equipped||{}).weapon||null,
        stash:(inv.stash||[]).filter(i=>i.type==='equipment'&&!i.equipped).map(i=>({id:i.id,key:i.name,slot:i.slot,pct:i.damage_bonus_pct})),
        shards:(st.gear_crafting||{}).shards||{},
        recipes:((st.gear_crafting||{}).recipes||[]).filter(r=>r.craftable).map(r=>r.rarity),
        headerText:(document.querySelector('[data-testid="gear-total-bonus"]')||{}).textContent||''
      };
    }""")


def _click_and_settle(page, selector: str, expected_js: str = "") -> None:  # type: ignore[no-untyped-def]
    page.wait_for_selector(selector, timeout=10000)
    page.wait_for_function("() => !(window.S && S.busy)", timeout=10000)
    page.click(selector)
    if expected_js:
        page.wait_for_function(expected_js, timeout=15000)
    else:
        page.wait_for_function("() => !(window.S && S.busy)", timeout=15000)
    page.wait_for_timeout(250)


def _raid_to_clear(page, x: int, y: int, tag: str) -> None:  # type: ignore[no-untyped-def]
    """Clear a dungeon through the page's own production transport."""
    for i in range(1, 6):
        status = page.evaluate(f"""async () => {{
          const st=window.S.status||{{}};
          const have=Math.floor((st.troops||{{}}).militia||0);
          try {{
            await apiPostConfirm('/api/game/command', {{type:'DUNGEON_RAID',
              payload:{{x:{x}, y:{y}, troops:{{militia:have}}, choice:'hold',
                       from_village_id:S.sess.village_id}},
              client_request_id:'{tag}_'+{i}}});
          }} catch(e) {{ return 'ERR '+e.message; }}
          const d=await apiGet('/api/game/dungeons/recent?limit=30');
          const run=(d.items||[]).find(it=>Number(it.x)==={x}&&Number(it.y)==={y});
          return run?String(run.outcome||run.winner||''):'pending';
        }}""")
        if isinstance(status, str) and status.startswith("ERR"):
            raise AssertionError(f"raid failed: {status}")
        if status in ("win", "loss"):
            if status == "loss":
                raise AssertionError(f"raid lost at {x},{y}")
            return
        page.wait_for_timeout(700)
    raise AssertionError(f"dungeon not cleared in browser: {x},{y}")


def _recent_run(page, x: int, y: int) -> Dict[str, Any]:  # type: ignore[no-untyped-def]
    return page.evaluate(f"""async () => {{
      const d=await apiGet('/api/game/dungeons/recent?limit=30');
      return (d.items||[]).find(it=>Number(it.x)==={x}&&Number(it.y)==={y})||null;
    }}""")


def _run_viewport(browser, *, base: str, wd: Path, out_dir: Path,
                  steps: List[Dict[str, Any]], step, console_errors: List[str],
                  width: int, height: int, tag: str) -> None:  # type: ignore[no-untyped-def]
    record_step = step

    def step(name: str, ok: bool, detail: str = "") -> bool:
        return record_step(f"{tag}_{name}", ok, detail)

    from clients.game_api.service import make_session_token
    world = _rj(wd / "world.json")
    villages = _rj(wd / "villages.json").get("villages") or {}
    village_id = next(k for k, v in villages.items()
                      if isinstance(v, dict) and v.get("owner_id") == PID)
    village = villages[village_id]
    session = {
        "player_id": PID,
        "session_token": make_session_token(PID, current_tick=int(world.get("tick") or 0), ttl_ticks=10000),
        "village_id": str(village_id),
        "x": int(village.get("x") or 0),
        "y": int(village.get("y") or 0),
    }
    page = _new_page(browser, width=width, height=height, base=base,
                     console_errors=console_errors, session=session)

    # 1) stash shows the earned drop with the contract bonus + comparison.
    _army(page)
    st = _panel_state(page)
    ok = (st["bonus"] == 0 and len(st["stash"]) == 1
          and st["stash"][0]["pct"] == 8 and st["shards"].get("rare_shard") == 12)
    step("stash_shows_earned_drop_and_shards", ok, canonical_dumps(st)[:220])
    stats_visible = page.evaluate("""() => {
      const row=document.querySelector('[data-testid^="gear-stats-"]');
      return !!row && (row.textContent||'').trim().length>0;
    }""")
    step("rng_stats_are_visible", bool(stats_visible), str(stats_visible))
    page.screenshot(path=str(out_dir / f"{tag}_01_stash.png"), full_page=False)

    item_id = st["stash"][0]["id"]

    # 2) equip via the real button -> authoritative projection changes.
    _click_and_settle(
        page,
        f'[data-testid="gear-equip-{item_id}"]',
        f"() => {{ const st=(window.S&&S.status)||{{}};"
        f" const w=(((st.inventory||{{}}).equipped||{{}}).weapon)||{{}};"
        f" return String(w.id||'')==={canonical_dumps(item_id)}"
        f" && Number((st.gear_combat||{{}}).damage_bonus_pct||0)===8; }}",
    )
    _army(page)
    st = _panel_state(page)
    ok = (st["bonus"] == 8 and st["weapon"] and st["weapon"]["id"] == item_id
          and "+8" in st["headerText"])
    step("equip_click_changes_authoritative_projection", ok, canonical_dumps(st)[:220])
    page.screenshot(path=str(out_dir / f"{tag}_02_equipped.png"))

    # 3) raid WITH gear: report feed explains the gear contribution.
    _raid_to_clear(page, *GEAR_RAID_POI, tag="uigearraid")
    run = _recent_run(page, *GEAR_RAID_POI)
    ok = bool(run and run.get("gear_damage_bonus_pct") == 8
              and run.get("gear_items") and run.get("outcome") == "win")
    step("gear_raid_report_carries_bonus", ok, canonical_dumps(run)[:220])

    # dungeon hub feed renders the player-language line.
    page.evaluate(
        "async () => {"
        " if (typeof openDungeonHubModal === 'function') {"
        "   await openDungeonHubModal();"
        " }"
        "}"
    )
    page.wait_for_selector('[data-testid="dungeon-gear-line"]', timeout=8_000)
    gear_line = page.evaluate("""() => {
      const el=document.querySelector('[data-testid="dungeon-gear-line"]');
      return el?el.textContent:null;
    }""")
    step("dungeon_feed_shows_gear_line", bool(gear_line and "+8" in gear_line),
         str(gear_line))
    page.screenshot(path=str(out_dir / f"{tag}_03_report_gear_line.png"))
    page.evaluate("() => { if(typeof closeGameModal==='function') closeGameModal(); }")

    # 4) unequip via the real button -> bonus gone.
    _army(page)
    _click_and_settle(
        page,
        '[data-testid="gear-unequip-weapon"]',
        "() => { const st=(window.S&&S.status)||{};"
        " return !((((st.inventory||{}).equipped||{}).weapon))"
        " && Number((st.gear_combat||{}).damage_bonus_pct||0)===0; }",
    )
    _army(page)
    st = _panel_state(page)
    step("unequip_click_removes_bonus", st["bonus"] == 0 and not st["weapon"],
         canonical_dumps(st)[:180])
    page.screenshot(path=str(out_dir / f"{tag}_04_unequipped.png"))

    # 5) raid with NO gear: report carries no gear line.
    _raid_to_clear(page, *NOGEAR_RAID_POI, tag="uinogear")
    run = _recent_run(page, *NOGEAR_RAID_POI)
    step("no_gear_raid_report_has_no_bonus",
         bool(run and int(run.get("gear_damage_bonus_pct") or 0) == 0
              and run.get("outcome") == "win"),
         canonical_dumps(run)[:200])

    # 6) salvage the sword via the real button: burns once, mints once (12 -> 13).
    _army(page)
    salvage_selector = f'[data-testid="gear-salvage-{item_id}"]'
    page.wait_for_selector(salvage_selector, timeout=10000)
    page.evaluate("sel => { const b=document.querySelector(sel); b.click(); b.click(); }", salvage_selector)
    page.wait_for_timeout(2800)
    page.reload(wait_until="domcontentloaded")
    page.wait_for_timeout(1800)
    _army(page)
    st = _panel_state(page)
    # New drops from the two browser raids appear in the stash; assert the sword
    # itself is gone and the shard wallet grew by exactly one rare shard.
    sword_gone = all(i["id"] != item_id for i in st["stash"])
    step("salvage_click_burns_once_mints_once",
         sword_gone and st["shards"].get("rare_shard") == 13, canonical_dumps(st)[:220])
    page.screenshot(path=str(out_dir / f"{tag}_05_salvaged.png"))

    # 7) craft via the real button: consumes 12 rare shards, creates one item.
    stash_before = {i["id"] for i in st["stash"]}
    craft_selector = '[data-testid="gear-craft-uncommon"]'
    page.wait_for_selector(craft_selector, timeout=10000)
    page.evaluate("sel => { const b=document.querySelector(sel); b.click(); b.click(); }", craft_selector)
    page.wait_for_timeout(2800)
    page.reload(wait_until="domcontentloaded")
    page.wait_for_timeout(1800)
    _army(page)
    st = _panel_state(page)
    new_items = [i for i in st["stash"] if i["id"] not in stash_before]
    ok = (len(new_items) == 1 and st["shards"].get("rare_shard") == 1)
    step("craft_click_consumes_shards_once_creates_one_item", ok, canonical_dumps(st)[:240])
    page.screenshot(path=str(out_dir / f"{tag}_06_crafted.png"))

    # 8) equip the crafted item via the real button.
    if new_items:
        crafted = new_items[0]
        _click_and_settle(
            page,
            f'[data-testid="gear-equip-{crafted["id"]}"]',
            f"() => {{ const st=(window.S&&S.status)||{{}};"
            f" const item=(((st.inventory||{{}}).equipped||{{}})"
            f"[{canonical_dumps(crafted['slot'])}])||{{}};"
            f" return String(item.id||'')==={canonical_dumps(crafted['id'])}; }}",
        )
        _army(page)
        st = _panel_state(page)
        step("crafted_item_equips", crafted["slot"] in st["equipped"],
             canonical_dumps({"crafted": crafted, "equipped": st["equipped"]})[:200])
        page.screenshot(path=str(out_dir / f"{tag}_07_crafted_equipped.png"))
    else:
        step("crafted_item_equips", False, "no crafted item")

    # 9) final geometry check after the complete interaction loop.
    _army(page)
    geom = page.evaluate("""() => {
          const panel=document.querySelector('[data-testid="hero-gear-panel"]');
          const r=panel.getBoundingClientRect();
          const btns=[...panel.querySelectorAll('button')].map(b=>{
            const br=b.getBoundingClientRect();
            return {w:br.width,h:br.height,right:br.right,left:br.left};
          });
          return {panelW:r.width, docOverflow:document.documentElement.scrollWidth>window.innerWidth+1,
                  clipped:btns.some(b=>b.w>2&&(b.left<-1||b.right>window.innerWidth+1))};
        }""")
    step(f"viewport_{tag}_no_clipping",
         bool(geom and not geom["docOverflow"] and not geom["clipped"]),
         canonical_dumps(geom))
    body_text = page.locator("body").inner_text()
    raw_codes = [code for code in ("item_not_found", "shard_recipe_missing_shards",
                                   "gear_affix_contract_invalid", "equip_gear_failed")
                 if code in body_text]
    step("no_raw_internal_codes", not raw_codes, canonical_dumps(raw_codes))
    page.screenshot(path=str(out_dir / f"{tag}_10_final.png"))
    page.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "reports" / "d2_gear"))
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()
    res = run_gate(out_dir=Path(args.out), headless=not args.headed)
    def safe_print(*parts: object) -> None:
        line = " ".join(str(part) for part in parts)
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(line.encode(encoding, errors="replace").decode(encoding))

    safe_print(res["verdict"])
    for s in res["steps"]:
        safe_print(("PASS " if s["ok"] else "FAIL "), s["name"], "-", s["detail"][:140])
    if res["console_errors"]:
        safe_print("console errors:", res["console_errors"][:5])
    return 0 if res["verdict"].endswith("PASS") else 1


if __name__ == "__main__":
    raise SystemExit(main())
