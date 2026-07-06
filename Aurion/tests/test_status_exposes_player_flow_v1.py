"""status.player_flow must be present (v645): the flow brain is wired to the API, not orphaned."""

from pathlib import Path

from game.mvp.tick_runner import init_workdir, run
from game.client_writer import write_command
from game.mvp.status_cli import read_status_summary


def _contract() -> str:
    return str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")


def test_status_contains_player_flow(tmp_path: Path):
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    write_command(str(wd), player_id="p1", command_type="FOUND_VILLAGE",
                  payload={"name": "P1"}, client_request_id="reg")
    run(str(wd), contract_path=_contract(), ticks=2)

    s = read_status_summary(str(wd), player_id="p1")
    assert "player_flow" in s, "status envelope must expose player_flow"
    pf = s["player_flow"]
    assert isinstance(pf, dict) and pf.get("schema") == "player_flow_v1"
    assert pf.get("current_goal") and pf.get("available_actions") is not None
