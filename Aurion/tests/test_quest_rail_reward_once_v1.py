"""Quest rail reward-once (v649): a CLAIMED quest is never re-offered as active (no double reward)."""

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run
from game.client_writer import write_command
from game.mvp.quests_v1 import build_quest_rail


def _contract() -> str:
    return str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")


def test_claimed_quest_is_not_reoffered(tmp_path: Path):
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    write_command(str(wd), player_id="p1", command_type="FOUND_VILLAGE",
                  payload={"name": "P1"}, client_request_id="reg")
    run(str(wd), contract_path=_contract(), ticks=2)

    first = build_quest_rail(str(wd), player_id="p1").get("active_id")
    assert first, "expected an active quest"

    # Simulate the claim system having recorded a reward for the active quest.
    players_path = wd / "players.json"
    pdoc = json.loads(players_path.read_text(encoding="utf-8"))
    p = pdoc.get("players", {}).get("p1") or {}
    p["claimed_quests"] = list(set((p.get("claimed_quests") or []) + [first]))
    pdoc.setdefault("players", {})["p1"] = p
    players_path.write_text(json.dumps(pdoc), encoding="utf-8")

    second = build_quest_rail(str(wd), player_id="p1").get("active_id")
    assert second != first, "a claimed quest must not be offered again (reward-once)"
