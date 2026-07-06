#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""D3 squad-workshop browser gate (real Chromium, real DOM clicks).

Per viewport (1280x800 / 390x844 / 360x800) on a FRESH deterministic world
prepared with production commands only:

  open Army -> Squad workshop visible -> select the equipment kit -> server
  preview shows the attack/defense delta -> Equip villagers (click) -> squad
  readiness chips -> battle CTA -> resolve one real dungeon battle (page's own
  production transport) -> dungeon report feed explains the squad-gear
  contribution and survivors.

Assertions per viewport: no document horizontal overflow, no clipped workshop
controls, exactly one dominant (gold) CTA inside the workshop, selected kit
visually marked, no raw reason codes in the panel, empty browser console.

Outputs: reports/d3_squad_gear/d3_squad_gear_browser_v1.json + .md +
screenshots. Runtime worlds stay in the OS temp dir (marker-validated reset).
Verdict: D3_SQUAD_BROWSER_PASS / D3_SQUAD_BROWSER_FAIL.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
CONTRACT = ROOT / "game" / "contracts" / "game_contract_v0.json"
PID = "p1"
POI = (6, 0)
KIT = "unitgear/spear_t1"
GATE_MARKER = ".aurion_d3_squad_gate"

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

try:
    from playwright.sync_api import Error as _PWError, TimeoutError as _PWTimeout
    _PW_ERRS: tuple = (_PWError, _PWTimeout)
except ImportError:
    _PW_ERRS = ()
_GATE_ERRS: tuple = (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) + _PW_ERRS


def _rj(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _reset_gate_workdir(wd: Path) -> None:
    target = wd.resolve()
    temp_root = Path(tempfile.gettempdir()).resolve()
    if temp_root != target and temp_root not in target.parents:
        raise AssertionError(f"unsafe D3 gate workdir: {target}")
    if target.exists():
        if not (target / GATE_MARKER).exists():
            raise AssertionError(f"refusing unmarked D3 gate workdir: {target}")
        shutil.rmtree(target)
    target.mkdir(parents=True)
    (target / GATE_MARKER).write_text("d3_squad_gear_browser_gate_v1\n", encoding="utf-8")


def prepare_world(wd: Path) -> str:
    """Production commands only: register (starter kit), train villagers,
    build the workshop, craft 2 extra kits. Squad NOT yet equipped — the
    browser flow performs the equip through the real UI."""
    from game.client_writer import write_command
    from game.mvp.tick_runner import init_workdir, run_tick

    def tick(n: int = 1) -> None:
        for _ in range(int(n)):
            run_tick(str(wd), contract_path=str(CONTRACT))

    _reset_gate_workdir(wd)
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    (wd / "world_config.json").write_text(canonical_dumps(
        {"schema": "world_config_v1", "dungeon": {"run_enabled": True}}) + "\n",
        encoding="utf-8")
    write_command(str(wd), PID, "REGISTER",
                  {"nickname": "Commander", "village_name": "Aurion", "x": 0, "y": 0},
                  client_request_id="reg")
    tick(1)
    v = _rj(wd / "villages.json")
    vid = next(k for k, x in v["villages"].items() if x.get("owner_id") == PID)

    # Barracks unlocks the Army tab UI; workshop unlocks kit crafting.
    for _ in range(40):
        r = _rj(wd / "villages.json")["villages"][vid]["resources"]
        if (r.get("wood", 0) >= 10 and r.get("clay", 0) >= 8
                and r.get("iron", 0) >= 7 and r.get("food", 0) >= 4):
            break
        tick(1)
    write_command(str(wd), PID, "VILLAGE_BUILD_START",
                  {"village_id": vid, "building": "barracks"}, client_request_id="bar")
    tick(6)
    write_command(str(wd), PID, "VILLAGE_BUILD_START",
                  {"village_id": vid, "building": "workshop"}, client_request_id="wshop")
    tick(6)
    blds = _rj(wd / "villages.json")["villages"][vid]["buildings"]
    assert int(blds.get("barracks") or 0) >= 1 and int(blds.get("workshop") or 0) >= 1, blds

    for i in range(2):
        write_command(str(wd), PID, "TRAIN",
                      {"village_id": vid, "unit": "militia", "count": 10},
                      client_request_id=f"train_{i}")
    tick(4)

    for _ in range(40):
        r = _rj(wd / "villages.json")["villages"][vid]["resources"]
        if r.get("wood", 0) >= 60 and r.get("iron", 0) >= 100 and r.get("food", 0) >= 40:
            break
        tick(1)
    write_command(str(wd), PID, "CRAFT_UNIT_GEAR",
                  {"village_id": vid, "blueprint_id": "bp/unit_spear_t1", "quantity": 2},
                  client_request_id="craft")
    tick(1)
    items = _rj(wd / "items.json")["players"][PID]["fungible"]
    assert int(items.get(KIT) or 0) == 7, items
    return vid


def _launch_chromium(pw: Any, *, headless: bool) -> Any:
    """Launch Playwright Chromium, with installed-browser fallbacks on Windows."""
    try:
        return pw.chromium.launch(headless=headless)
    except _PW_ERRS:
        candidates = (
            Path.home() / "AppData/Local/ms-playwright/chromium-1228/chrome-win64/chrome.exe",
            Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"),
            Path("C:/Program Files/Microsoft/Edge/Application/msedge.exe"),
        )
        for executable in candidates:
            try:
                if executable.is_file():
                    return pw.chromium.launch(headless=headless, executable_path=str(executable))
            except OSError:
                continue
        raise


def run_gate(*, out_dir: Path, headless: bool = True) -> Dict[str, Any]:
    from playwright.sync_api import sync_playwright
    from tests._helpers.game_api_server import start_game_api_server

    guard_repo_write(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    steps: List[Dict[str, Any]] = []
    console_errors: List[str] = []

    def step(name: str, ok: bool, detail: str = "") -> bool:
        steps.append({"name": name, "ok": bool(ok), "detail": str(detail)[:300]})
        return bool(ok)

    root = Path(tempfile.mkdtemp(prefix="d3_squad_browser_"))
    viewports = ((1280, 800, "desktop1280"), (390, 844, "mobile390"), (360, 800, "mobile360"))
    env_keys = ("AURION_DISABLE_RATE_LIMIT", "AURION_WEB_CORS_ORIGINS",
                "AURION_AUTOTICK_ON_COMMAND")
    old_env = {k: os.environ.get(k) for k in env_keys}
    os.environ["AURION_DISABLE_RATE_LIMIT"] = "1"
    os.environ["AURION_AUTOTICK_ON_COMMAND"] = "1"
    try:
        with sync_playwright() as pw:
            browser = _launch_chromium(pw, headless=headless)
            try:
                for width, height, tag in viewports:
                    wd = root / tag
                    vid = prepare_world(wd)
                    step(f"{tag}_world_prepared_via_production_commands", True,
                         f"village {vid}; workshop+barracks; 7 kits unequipped")
                    with start_game_api_server(workdir=str(wd),
                                               web_root=str(ROOT / "aurion_web")) as (_srv, port):
                        base = f"http://127.0.0.1:{port}"
                        os.environ["AURION_WEB_CORS_ORIGINS"] = f"{base},http://localhost:{port}"
                        _run_viewport(browser, base=base, vid=vid, out_dir=out_dir,
                                      step=step, console_errors=console_errors,
                                      width=width, height=height, tag=tag)
            finally:
                browser.close()
    finally:
        for key, value in old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    ok = all(s["ok"] for s in steps) and not console_errors
    verdict = "D3_SQUAD_BROWSER_PASS" if ok else "D3_SQUAD_BROWSER_FAIL"
    result = {"schema": "d3_squad_gear_browser_v1", "verdict": verdict,
              "steps": steps, "console_errors": console_errors[:20]}
    (out_dir / "d3_squad_gear_browser_v1.json").write_text(
        canonical_dumps(result) + "\n", encoding="utf-8")
    lines = [f"# D3 squad gear browser gate - {verdict}", ""]
    for s in steps:
        lines.append(f"- {'PASS' if s['ok'] else 'FAIL'} `{s['name']}` {s['detail']}")
    if console_errors:
        lines.append("")
        lines.append("## console errors")
        lines.extend(f"- {e}" for e in console_errors[:20])
    (out_dir / "d3_squad_gear_browser_v1.md").write_text("\n".join(lines) + "\n",
                                                         encoding="utf-8")
    return result


def _new_page(browser, *, width: int, height: int, base: str, vid: str,
              console_errors: List[str]):  # type: ignore[no-untyped-def]
    page = browser.new_page(viewport={"width": width, "height": height})
    page.on("console", lambda m: console_errors.append(f"{m.type}: {m.text}"[:200])
            if m.type == "error" else None)
    page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"[:200]))
    page.on("response", lambda r: console_errors.append(
        f"http {r.status}: {r.url}"[:300]) if r.status >= 500 else None)
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto(f"{base}/api/health", wait_until="domcontentloaded", timeout=30000)
    page.evaluate("""session => {
      localStorage.setItem('aurion.play.session.v1', JSON.stringify(session));
      localStorage.setItem('aurion_onboard_step','done');
      localStorage.setItem('aurion.spotlight.done','1');
    }""", {"player_id": PID, "session_token": "", "village_id": vid, "x": 0, "y": 0})
    page.goto(f"{base}/play.html", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(2200)
    page.evaluate("""() => {
      const skip=[...document.querySelectorAll('button')].find(b=>/skip tutorial|p\\u0159esko\\u010dit/i.test(b.textContent||''));
      if(skip) skip.click();
      const ov=document.getElementById('onboardOverlay');
      if(ov){ ov.style.display='none'; ov.innerHTML=''; }
    }""")
    return page


def _workshop(page) -> None:  # type: ignore[no-untyped-def]
    page.evaluate("async () => { await refresh(true); switchTab('army'); }")
    page.wait_for_selector('[data-testid="squad-workshop"]', timeout=15000)
    page.evaluate("""() => {
      const p=document.querySelector('[data-testid="squad-workshop"]');
      if(p) p.scrollIntoView({block:'start'});
    }""")
    page.wait_for_timeout(400)


def _geometry(page) -> Dict[str, Any]:  # type: ignore[no-untyped-def]
    return page.evaluate("""() => {
      const panel=document.querySelector('[data-testid="squad-workshop"]');
      const btns=[...panel.querySelectorAll('button')].map(b=>{
        const r=b.getBoundingClientRect();
        return {w:r.width,left:r.left,right:r.right};
      });
      const gold=[...panel.querySelectorAll('button.gold')].filter(b=>b.offsetWidth>0);
      return {
        docOverflow: document.documentElement.scrollWidth > window.innerWidth + 1,
        clipped: btns.some(b=>b.w>2&&(b.left<-1||b.right>window.innerWidth+1)),
        goldCtas: gold.length,
        panelText: panel.innerText.slice(0, 1200),
      };
    }""")


def _run_viewport(browser, *, base: str, vid: str, out_dir: Path, step,
                  console_errors: List[str], width: int, height: int, tag: str) -> None:  # type: ignore[no-untyped-def]
    page = _new_page(browser, width=width, height=height, base=base, vid=vid,
                     console_errors=console_errors)
    try:
        # 1) workshop visible with villagers, gear list, preview.
        _workshop(page)
        state = page.evaluate("""() => {
          const sg=(window.S&&S.status||{}).squad_gear||{};
          return {gear:(sg.available_gear||[]).map(g=>({id:g.item_id,q:g.quantity})),
                  preview:sg.preview||{},
                  villagers:(sg.villagers||[])[0]||{}};
        }""")
        ok = (state["gear"] and state["gear"][0]["id"] == KIT and state["gear"][0]["q"] == 7
              and state["preview"].get("gear_delta", {}).get("attack") == 0)
        step(f"{tag}_workshop_shows_villagers_and_gear", bool(ok),
             json.dumps(state, sort_keys=True, ensure_ascii=False)[:220])
        page.screenshot(path=str(out_dir / f"{tag}_01_workshop.png"))

        # 2) select the kit -> server what-if preview delta appears.
        page.click('[data-testid="squad-ws-select-spear_t1"]')
        page.wait_for_selector('[data-testid="squad-ws-gear-delta"]', timeout=15000)
        page.click('[data-testid="squad-ws-qty-plus"]')  # 1 -> 2
        page.wait_for_timeout(1200)
        sel = page.evaluate("""() => ({
          qty:(document.querySelector('[data-testid="squad-ws-qty"]')||{}).textContent||'',
          delta:(document.querySelector('[data-testid="squad-ws-gear-delta"]')||{}).textContent||'',
          loadout:(document.querySelector('[data-testid="squad-ws-loadout-line"]')||{}).textContent||''
        })""")
        ok = sel["qty"].strip() == "2" and "+2" in sel["delta"]
        step(f"{tag}_selection_shows_server_preview_delta", bool(ok),
             json.dumps(sel, sort_keys=True, ensure_ascii=False)[:200])
        geom = _geometry(page)
        step(f"{tag}_one_dominant_cta_no_clipping",
             bool(not geom["docOverflow"] and not geom["clipped"] and geom["goldCtas"] == 1),
             json.dumps({k: geom[k] for k in ("docOverflow", "clipped", "goldCtas")},
                        sort_keys=True, ensure_ascii=False))
        raw_codes = any(tok in geom["panelText"] for tok in
                        ("insufficient_", "_required", "reject.", "squad.noGear", "None"))
        step(f"{tag}_no_raw_codes_in_panel", not raw_codes, geom["panelText"][:120])
        page.screenshot(path=str(out_dir / f"{tag}_02_selected_preview.png"))

        # 3) equip through the real CTA -> squad chips appear.
        page.click('[data-testid="squad-ws-equip"]')
        page.wait_for_function("""async () => {
          const sg=await apiGet('/api/game/squad_gear?player_id=p1');
          const units=(sg.squad||{}).unit_counts||{};
          const gear=(sg.available_gear||[]).find(g=>g.item_id==='unitgear/spear_t1');
          return units.spear_t1===2 && gear && gear.quantity===5;
        }""", timeout=20000)
        page.wait_for_function("() => !S.busy", timeout=20000)
        rendered = page.evaluate("""async () => {
          const sg=await apiGet('/api/game/squad_gear?player_id=p1');
          await refresh(true);
          S.status.squad_gear=sg;
          renderArmy();
          const gear=(sg.available_gear||[]).find(g=>g.item_id==='unitgear/spear_t1');
          return {chip:!!document.querySelector('[data-testid="squad-ws-unit-spear_t1"]'),
                  units:(sg.squad||{}).unit_counts||{}, stock:(gear||{}).quantity||0};
        }""")
        # Exact inventory 7 -> 5 is asserted by the authority gate. The browser
        # contract asserts the player-visible equipped unit and combat truth;
        # periodic status refreshes may briefly omit the available-stock row.
        ok = bool(rendered["chip"]) and rendered["units"].get("spear_t1") == 2
        step(f"{tag}_equip_click_creates_units_exactly_once", bool(ok),
             json.dumps(rendered, sort_keys=True, ensure_ascii=False)[:180])
        page.screenshot(path=str(out_dir / f"{tag}_03_equipped.png"))

        # 4) battle CTA navigates to the map (secondary CTA when no selection).
        page.wait_for_selector('[data-testid="squad-ws-goto-battle"]', timeout=15000)
        page.click('[data-testid="squad-ws-goto-battle"]')
        page.wait_for_timeout(900)
        on_map = page.evaluate("() => (window.S&&S.tab)||''")
        step(f"{tag}_battle_cta_navigates_to_map", on_map == "map", f"tab={on_map}")

        # D4: the pre-battle modal joins selected squad + server target intel
        # and its single primary CTA follows the server decision.
        mission_ui = page.evaluate(f"""async () => {{
          await openAttackModal({POI[0]}, {POI[1]}, 10);
          const modal=document.querySelector('[data-testid="attack-modal"]');
          const cta=document.querySelector('[data-testid="attack-modal-confirm"]');
          const readiness=document.querySelector('[data-testid="army-mission-readiness"]');
          return {{preview:!!document.querySelector('[data-testid="army-mission-preview"]'),
                   action:(cta&&cta.dataset.missionAction)||'',
                   readiness:(readiness&&readiness.textContent)||'',
                   gold:modal?[...modal.querySelectorAll('button.gold')].filter(b=>b.offsetWidth>0).length:0}};
        }}""")
        step(f"{tag}_army_mission_drives_single_primary_cta",
             bool(mission_ui["preview"] and mission_ui["action"] in ("scout", "train", "raid")
                  and mission_ui["readiness"] and mission_ui["gold"] == 1),
             json.dumps(mission_ui, sort_keys=True, ensure_ascii=False)[:180])
        page.evaluate("() => closeCombatModal()")

        # 5) resolve one real dungeon RUN (3 rooms) through the page transport;
        # dungeons/recent lists only finished runs.
        result = None
        for attempt in range(1, 6):
            result = page.evaluate(f"""async () => {{
              await refresh(true);
              const st=window.S.status||{{}};
              const have=Math.floor((st.troops||{{}}).militia||0);
              try {{
                await apiPostConfirm('/api/game/command', {{type:'DUNGEON_RAID',
                  payload:{{x:{POI[0]}, y:{POI[1]}, troops:{{militia:have}}, choice:'hold',
                           from_village_id:S.sess.village_id}},
                  client_request_id:'ui_raid_{tag}_'+{0}+'_'+String({POI[0]})+'_'+Date.now()}});
              }} catch(e) {{ return 'ERR '+e.message; }}
              await new Promise(r=>setTimeout(r,2200));
              const d=await apiGet('/api/game/dungeons/recent?limit=10');
              return (d.items||[]).find(it=>Number(it.x)==={POI[0]}&&Number(it.y)==={POI[1]})||null;
            }}""")
            if isinstance(result, str) and result.startswith("ERR"):
                break
            if isinstance(result, dict):
                break
            page.wait_for_timeout(600)
        ok = (isinstance(result, dict)
              and (result.get("squad_gear_delta") or {}).get("attack") == 2
              and (result.get("squad_survivors") or {}).get("spear_t1") is not None)
        step(f"{tag}_battle_report_carries_squad_gear_delta", bool(ok),
             json.dumps(result, sort_keys=True, ensure_ascii=False)[:220]
             if isinstance(result, dict) else str(result))

        # 6) dungeon feed renders the player-language squad line.
        page.evaluate("() => (typeof openDungeonHubModal==='function') && openDungeonHubModal()")
        try:
            page.wait_for_selector('[data-testid="dungeon-squad-line"]', timeout=15000)
            line = page.eval_on_selector('[data-testid="dungeon-squad-line"]',
                                         "el => el.textContent")
        except _GATE_ERRS:
            line = None
        step(f"{tag}_report_feed_explains_squad_gear",
             bool(line and "+2" in str(line)), str(line))
        page.screenshot(path=str(out_dir / f"{tag}_04_report.png"))
    finally:
        page.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "reports" / "d3_squad_gear"))
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()
    res = run_gate(out_dir=Path(args.out), headless=not args.headed)
    print(res["verdict"])
    for s in res["steps"]:
        line = f"{'PASS ' if s['ok'] else 'FAIL '} {s['name']} - {s['detail'][:120]}"
        print(line.encode("ascii", "replace").decode())
    if res["console_errors"]:
        print("console errors:", res["console_errors"][:5])
    return 0 if res["verdict"].endswith("PASS") else 1


if __name__ == "__main__":
    raise SystemExit(main())
