"""A won raid must actually pay — loot ~= the world's loot_percent of the defender's stock.

Unit bug this slice fixes: world loot_percent is a FRACTION (0.20 = 20%, matching the
world-creation default 0.12 and season_buff_vote's ".0%" formatting), but
battle_v1._parse_pct_bp read a float as a percent-VALUE (0.20 -> 20 basis points -> 0.20%).
So a raid on a camp/village looted stock*0.0020 -> rounds to 0 for first-hour stock sizes.
Combat had no payoff, which empties the whole combat decision space (troop count, target,
tier, risk all pay the same: nothing).

This drives the real resolver end to end (win a raid, read the report loot) and asserts the
attacker carries home a meaningful share (~20%), not ~0.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from game.client_writer import write_command, ensure_player_and_village
import pytest

from game.mvp.tick_runner import init_workdir, run

pytestmark = [pytest.mark.product]


def _load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _contract() -> str:
    return str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")


def test_won_raid_loots_meaningful_share_of_defender_stock(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    contract = _contract()

    # loot_percent as a fraction: 0.20 == 20% of defender stock.
    world = _load(wd / "world.json")
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    params["loot_percent"] = 0.20
    params["max_loot_percent"] = 1.0
    world["params"] = params
    (wd / "world.json").write_text(json.dumps(world, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")

    ensure_player_and_village(str(wd), "atk", player_name="Raider", village_name="A", client_request_id="ra")
    ensure_player_and_village(str(wd), "def", player_name="Victim", village_name="D", client_request_id="rd")
    run(str(wd), contract_path=contract, ticks=1)

    villages = _load(wd / "villages.json")
    vmap = villages.get("villages") or {}
    va = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "atk")
    vd = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "def")

    # Attacker rich enough to train a crushing army; defender holds a big, known stock and
    # a token garrison so the raid is a clean win with a large loot ceiling.
    for _vid, res in ((va, {"wood": 500, "clay": 500, "iron": 500, "food": 500}),
                      (vd, {"wood": 1000, "clay": 1000, "iron": 1000, "food": 1000})):
        _v = vmap.get(_vid) or {}
        _v["resources"] = res
        vmap[_vid] = _v
    villages["villages"] = vmap
    (wd / "villages.json").write_text(json.dumps(villages, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")

    write_command(str(wd), "atk", "TRAIN", {"village_id": va, "unit": "militia", "count": 60}, client_request_id="ta")
    write_command(str(wd), "def", "TRAIN", {"village_id": vd, "unit": "militia", "count": 1}, client_request_id="td")
    run(str(wd), contract_path=contract, ticks=3)

    # Re-seed the defender's stock right before the raid (production/upkeep may have moved it), and
    # seed the attacker's army DIRECTLY. 76ec227 (train time scales with army size) made 60 militia
    # take ceil(60/5)*2 = 24 ticks, so the old TRAIN+run(ticks=3) left 0 troops and the ATTACK was
    # rejected (not_enough_troops) — no battle, no report. This test is about raid LOOT, not training
    # time, so seed the army the same way the sibling PvP test does.
    villages = _load(wd / "villages.json")
    vmap = villages.get("villages") or {}
    dv = vmap.get(vd) or {}
    dv["resources"] = {"wood": 1000, "clay": 1000, "iron": 1000, "food": 1000}
    vmap[vd] = dv
    av = vmap.get(va) or {}
    av["troops"] = {"militia": 60}
    vmap[va] = av
    villages["villages"] = vmap
    (wd / "villages.json").write_text(json.dumps(villages, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")

    write_command(str(wd), "atk", "ATTACK",
                  {"from_village_id": va, "to_village_id": vd, "troops": {"militia": 55},
                   "attacker_tactic": "AGGRESSIVE_PUSH", "defender_tactic": "FORTIFY_DELAY"},
                  client_request_id="atk1")
    run(str(wd), contract_path=contract, ticks=8)

    reports = sorted((wd / "reports").glob("battle_*.json"))
    assert reports, "expected a battle report"
    rep = _load(reports[-1])
    outcome = rep.get("outcome") or rep.get("summary") or {}
    winner = str(outcome.get("winner") or rep.get("winner") or "").upper()
    assert winner == "ATTACKER", f"raid should win to loot; winner={winner} rep={rep.get('winner')}"

    loot = outcome.get("loot") or rep.get("loot") or {}
    total_loot = sum(int(loot.get(k) or 0) for k in ("wood", "clay", "iron", "food"))
    # 20% of a 4x1000 stock is ~800 total. Pre-fix (0.20% of stock) rounds to ~0.
    assert total_loot >= 400, (
        f"a won raid at loot_percent=0.20 must carry home a meaningful share of the "
        f"defender's 4x1000 stock (~20%); got loot={loot} (total {total_loot}). "
        f"Pre-fix this was ~0 because the float was read as 0.20% not 20%."
    )
