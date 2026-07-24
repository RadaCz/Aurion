"""#24 spine guard: the guided back half runs spawn -> gear, end to end, through the REAL DUNGEON_RAID
handler (the one /api/game/command dispatches to — NOT the dead /quick/* routes).

Before the fix the keyless player's tutorial expedition minted a tier-2 key while every reachable
dungeon is tier-1 (needs key/dungeon_t1), so the earned key could not open the dungeon the guided quest
t2_spend_dungeon_key points at — the back half was unreachable. This drives the whole chain and proves:
  6. the tutorial expedition mints a key/dungeon_t1 (the fix),
  7. that EARNED t1 key opens the reachable tier-1 dungeon and is consumed EXACTLY ONCE at run creation
     (clearing then rewards the next key — progression, not a double-mint),
  8. clearing the run drops hero gear (equipping it boosts combat — see test_dungeon_gear_damage_bonus).

Setup shortcuts (same style as test_art7_played_profile_key_consume): troops/position/hero-xp are
written directly to model a player who has trained + leveled — a fresh starter cannot clear a tier-1
dungeon (squad cap 8 vs 8-10 enemies per room), which is correct difficulty, so STEP 8 needs a developed
hero. STEP 6/7 (the tier-consistency the fix delivers) hold for the fresh starter too.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.world_config import load_world_config
from game.mvp.dungeon_raid import read_dungeon_run
from tools.apply_played_world_profile_v1 import apply_played_world_profile, played_profile_flags

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = str(ROOT / "game" / "contracts" / "game_contract_v0.json")
TMPL = json.loads((ROOT / "game" / "content" / "expeditions" / "tutorial_keyrun.json").read_text(encoding="utf-8"))
DUNGEON_XY = (6, 0)  # nearest tier-1 dungeon POI on seed 1
PID = "p1"


def test_earned_tutorial_key_opens_tier1_dungeon_and_drops_gear(tmp_path: Path) -> None:
    wd = tmp_path
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    apply_played_world_profile(wd)
    flags = played_profile_flags(load_world_config(str(wd)))
    assert flags["run_enabled"] and flags["require_dungeon_key"] and flags["hero_model_enabled"]

    def tick(n: int = 1) -> None:
        for _ in range(n):
            run_tick(str(wd), contract_path=CONTRACT)

    def rj(name: str) -> dict:
        return json.loads((wd / name).read_text(encoding="utf-8"))

    def wj(name: str, doc: dict) -> None:
        (wd / name).write_text(json.dumps(doc, sort_keys=True) + "\n", encoding="utf-8")

    def t1_keys() -> int:
        fung = (((rj("items.json").get("players") or {}).get(PID) or {}).get("fungible") or {})
        return int(fung.get("key/dungeon_t1") or 0)

    def exp_status(eid: str) -> str:
        for it in rj("expeditions.json").get("items") or []:
            if str(it.get("expedition_id")) == eid:
                return str(it.get("status") or "")
        return ""

    def gear_count() -> int:
        if not (wd / "inventory.json").exists():
            return 0
        its = rj("inventory.json").get("items") or []
        return sum(1 for it in its if isinstance(it, dict) and str(it.get("type") or "") == "equipment")

    # --- spawn: village + hero + troops ---
    write_command(str(wd), PID, "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "reg")
    tick()
    vdoc = rj("villages.json")
    vid = next(k for k, v in vdoc["villages"].items() if str(v.get("owner_id") or "") == PID)
    vdoc["villages"][vid]["troops"] = {"militia": 60}
    wj("villages.json", vdoc)
    write_command(str(wd), PID, "HERO_CREATE", {}, "hero")
    tick()

    # --- STEP 6: earn a tier-1 key via the tutorial expedition ---
    write_command(str(wd), PID, "EXPEDITION_SEND",
                  {"hero_id": f"hero_{PID}", "expedition_key": "tutorial_keyrun", "from_village_id": vid}, "exp_send")
    tick()
    eid = str((rj("expeditions.json").get("items") or [{}])[0].get("expedition_id") or "")
    for _ in range(12):
        if exp_status(eid) != "SENT":
            break
        tick()
    write_command(str(wd), PID, "EXPEDITION_START", {"expedition_id": eid}, "exp_start")
    tick()
    for hop in range(8):
        if exp_status(eid) == "RESOLVED":
            break
        cur = [it for it in rj("expeditions.json").get("items") or [] if str(it.get("expedition_id")) == eid][0]
        step = [s for s in TMPL["steps"] if s["id"] == cur["current_step_id"]][0]
        write_command(str(wd), PID, "EXPEDITION_CHOOSE",
                      {"expedition_id": eid, "choice_id": step["choices"][0]["id"]}, f"exp_ch_{hop}")
        tick()
    assert exp_status(eid) == "RESOLVED"
    k0 = t1_keys()
    assert k0 >= 1, f"STEP 6: the tutorial expedition must mint key/dungeon_t1 (was a useless t2); got {k0}"

    # --- develop the hero so a tier-1 dungeon is CLEARABLE (a fresh starter cannot; correct difficulty) ---
    hdoc = rj("heroes.json")
    hlist = hdoc.get("heroes") if isinstance(hdoc.get("heroes"), list) else hdoc.get("items")
    for h in (hlist or []):
        if isinstance(h, dict) and (str(h.get("owner_id") or "") == PID or str(h.get("player_id") or "") == PID):
            h["xp"] = 2500  # hero_level_from_xp -> ~26; squad cap + hero damage suffice to clear tier-1
    wj("heroes.json", hdoc)
    pdoc = rj("players.json")
    pdoc["players"][PID]["x"], pdoc["players"][PID]["y"] = DUNGEON_XY
    wj("players.json", pdoc)

    # --- STEP 7 + 8: spend the earned key on the tier-1 dungeon (real DUNGEON_RAID), clear it, get gear ---
    gear_before = gear_count()
    t1_at_creation = None
    statuses = []
    for room in range(5):
        write_command(str(wd), PID, "DUNGEON_RAID",
                      {"x": DUNGEON_XY[0], "y": DUNGEON_XY[1], "troops": {"militia": 30},
                       "choice": "hold", "tactic": "AGGRESSIVE_PUSH"}, f"draid_{room}")
        tick(2)
        run = read_dungeon_run(str(wd), PID, DUNGEON_XY[0], DUNGEON_XY[1])
        if t1_at_creation is None:  # right after the run is created — the key gate fires exactly here
            t1_at_creation = t1_keys()
        st = (run or {}).get("status")
        statuses.append(st)
        if st in ("CLEARED", "FAILED"):
            break

    # STEP 7: the earned t1 key is consumed EXACTLY ONCE at run creation (clearing later re-grants the
    # NEXT key as loot — progression, not a double-mint, so we assert the consumption at creation).
    assert t1_at_creation == k0 - 1, \
        f"STEP 7: opening the tier-1 dungeon must consume exactly one key/dungeon_t1; {k0} -> {t1_at_creation}"
    # STEP 8: a cleared run drops hero gear.
    assert statuses[-1] == "CLEARED", f"STEP 8: developed hero must be able to clear the tier-1 dungeon; got {statuses}"
    assert gear_count() > gear_before, \
        f"STEP 8: clearing the dungeon must drop hero gear; {gear_before} -> {gear_count()}"
