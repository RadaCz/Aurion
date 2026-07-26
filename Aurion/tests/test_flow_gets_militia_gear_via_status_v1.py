"""B9 (faithful drive 2026-07-26): the guided flow must see the village's EQUIPPED militia_gear.

B8 sized the guided dungeon party as cap - equipped_gear_bodies and the arm step's "(x/5)" counter
reads the equipped count — but read_status_summary handed build_player_flow a village dict of only
{id, resources, buildings}, OMITTING militia_gear. So the real flow was gear-blind: gear_bodies=0 →
the dungeon party = cap (squad_too_large on every no-drain guest), and the arm counter froze at "0/5"
while gear was actually equipped. The B8/B3 logic was correct; the wiring starved it.

This guard exercises the REAL boundary (read_status_summary → status.player_flow), NOT a hand-built
status dict — the hand-built status is exactly what let the B8 guard pass while the live path failed.
"""

from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.status_cli import read_status_summary


def _contract() -> str:
    return str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")


# Tutorial steps before t2_arm_villager — latched so the arm step is the active one for a bare setup.
_PRIOR_TO_ARM = [
    "t2_found_village", "t2_build_farm", "t2_build_barracks", "t2_train_militia", "t2_train_scout",
    "t2_scout_target", "t2_npc_win", "t2_threat_noticed", "t2_build_workshop", "t2_dd_expedition",
]


def test_status_feeds_equipped_militia_gear_to_the_guided_flow(tmp_path: Path):
    from tools.apply_played_world_profile_v1 import apply_played_world_profile

    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=123, season_length_ticks=1000)
    apply_played_world_profile(wd)

    def tick():
        run_tick(str(wd), contract_path=_contract())

    def rj(name):
        return json.loads((wd / name).read_text(encoding="utf-8"))

    def wj(name, doc):
        (wd / name).write_text(json.dumps(doc, sort_keys=True) + "\n", encoding="utf-8")

    write_command(str(wd), "p1", "REGISTER", {"nickname": "P", "village_name": "V", "x": 0, "y": 0}, "reg")
    write_command(str(wd), "p1", "HERO_CREATE", {}, "hero")
    tick()
    vdoc = rj("villages.json")
    vid = next(k for k, v in vdoc["villages"].items() if v.get("owner_id") == "p1")
    vv = vdoc["villages"][vid]
    vv["troops"] = {"militia": 6, "scout": 0}
    vv.setdefault("buildings", {}).update({"farm": 1, "barracks": 1, "workshop": 1, "crop_field": 1})
    vv["militia_gear"] = {"unitgear/spear_t1": 3}  # 3 of 5 equipped → arm step ACTIVE
    wj("villages.json", vdoc)
    # latch the prior tutorial steps so t2_arm_villager is the active quest
    wj("quest_latch.json", {"schema": "quest_latch_v1", "players": {"p1": sorted(_PRIOR_TO_ARM)}})
    tick()

    s = read_status_summary(str(wd), player_id="p1")
    assert (s.get("quest_rail") or {}).get("active_id") == "t2_arm_villager", (
        "test setup: the arm step should be active after latching the prior quests"
    )
    pf = s.get("player_flow") or {}
    arm = next((a for a in (pf.get("available_actions") or [])
                if a.get("id") in ("craft_spear", "equip_villagers")), None)
    assert arm, "the guided arm CTA must be present at the arm step"
    have = (arm.get("label_params") or {}).get("have")
    assert have == 3, (
        f"B9: the flow (via read_status_summary) must see the 3 EQUIPPED spears, not a gear-blind 0; "
        f"got have={have!r}. read_status_summary must pass village.militia_gear into build_player_flow."
    )
