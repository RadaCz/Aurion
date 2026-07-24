"""B2 (playtest 2026-07-24): the guided first raid must stay reachable AND winnable.

Two coupled defects made the guided back half unreachable on an aged world:
  (1) player_flow read the camp's "recommended" force (1.5x its LIVE garrison) with no cap, so once the
      camp grew the guided CTA offered "Train militia (mil/recommended)" forever and never reached the
      raid CTA — an endless train-wall.
  (2) the NPC-progression drip (tick_runner P34.2) escalated npc_village_0 — the tutorial's deliberately
      WEAK first-raid camp (seeded ~4, "beatable by ~5") — up to 50 militia, so even a forced raid lost.

Guards: the guided combat branch caps recommended to a reachable force (raid fires at mil>=cap), and the
tutorial camp's militia stays capped no matter how long the world runs.
"""

from __future__ import annotations

from pathlib import Path

from game.mvp.player_flow_v1 import build_player_flow, _GUIDED_FIRST_RAID_RECOMMENDED_CAP
from game.mvp.tick_runner import init_workdir, run
from game.client_writer import write_command


def _contract() -> str:
    return str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")


def _status(*, militia: int, recommended: int):
    return {
        "village_id": "v1",
        "village": {"id": "v1", "buildings": {"farm": 3, "barracks": 1},
                    "resources": {"wood": 600, "clay": 400, "iron": 400, "crop": 500}},
        "troops": {"militia": militia, "scout": 1},
        "quest_rail": {"active_id": "t2_npc_win", "first_combat_done": False, "label": "Win Your First Battle"},
        "target_deck": [{
            "action_kind": "scout", "action_reason": "outmatched", "known": True,
            "recommended_troops": {"militia": recommended}, "tile": {"x": 5, "y": 0},
            "headline": "NPC camp (5,0)", "action": {"api": "/api/game/quick/scout", "payload": {"x": 5, "y": 0}},
        }],
    }


def _primary(pf):
    return next((a for a in (pf.get("available_actions") or []) if a.get("primary")), None)


def _is_raid(a):
    s = (str((a or {}).get("id", "")) + " " + str((a or {}).get("api", ""))).lower()
    return "raid" in s or "attack" in s


def test_guided_recommended_is_capped_so_the_raid_fires():
    # A wildly-reinforced camp (recommended 42) must NOT trap the guided flow: once the player has the
    # capped force, the raid CTA fires (my #3 behaviour) instead of "Train militia" forever.
    pf = build_player_flow(_status(militia=_GUIDED_FIRST_RAID_RECOMMENDED_CAP, recommended=42), player_id="p1")
    assert _is_raid(_primary(pf)), (
        f"at the capped force the guided primary must be the raid, not endless train; got {_primary(pf)}"
    )
    # Below the cap it still trains (honest — you do need an army).
    pf2 = build_player_flow(_status(militia=_GUIDED_FIRST_RAID_RECOMMENDED_CAP - 2, recommended=42), player_id="p1")
    prim2 = _primary(pf2)
    assert prim2 and "train" in str(prim2.get("id", "")).lower(), f"under the cap it should train; got {prim2}"


def test_tutorial_camp_militia_stays_capped_over_time(tmp_path: Path):
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=1, season_length_ticks=2000)
    write_command(str(wd), player_id="p1", command_type="FOUND_VILLAGE", payload={"name": "P1"}, client_request_id="reg")
    # Run well past many 50-tick drips (500 ticks = 10 drips); uncapped this would climb toward 50.
    run(str(wd), contract_path=_contract(), ticks=500)
    import json
    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    nv = (vdoc.get("villages") or {}).get("npc_village_0")
    if not isinstance(nv, dict):
        return  # this seed/world has no npc_village_0 — nothing to cap
    mil = int((nv.get("troops") or {}).get("militia") or 0)
    assert mil <= _GUIDED_FIRST_RAID_RECOMMENDED_CAP, (
        f"the tutorial's weak first camp must stay beatable — npc_village_0 militia climbed to {mil} "
        f"(cap {_GUIDED_FIRST_RAID_RECOMMENDED_CAP}) over 500 ticks"
    )
