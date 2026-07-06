"""Quest rail (v649): advances from REAL world state, not UI clicks; reward-once via claim tracking."""

from pathlib import Path

from game.mvp.tick_runner import init_workdir, run
from game.client_writer import write_command
from game.mvp.quests_v1 import build_quest_rail, compute_player_quests
from game.mvp.status_cli import read_status_summary


def _contract() -> str:
    return str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")


def _setup(wd: Path):
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    write_command(str(wd), player_id="p1", command_type="FOUND_VILLAGE",
                  payload={"name": "P1"}, client_request_id="reg")
    run(str(wd), contract_path=_contract(), ticks=2)


def _farm_quest_done(wd: Path) -> bool:
    res = compute_player_quests(str(wd), player_id="p1", questline="tutorial_v2")
    q = next((x for x in res.get("quests", []) if x.get("id") == "t2_build_farm"), {})
    return bool(q.get("done") or q.get("completed"))


def _village_id(wd: Path) -> str:
    s = read_status_summary(str(wd), player_id="p1")
    return str(s.get("village_id") or "")


def test_rail_has_active_objective_with_progress_and_reward(tmp_path: Path):
    wd = tmp_path / "gw"
    _setup(wd)
    rail = build_quest_rail(str(wd), player_id="p1")
    assert rail.get("schema") == "quest_rail_v1"
    assert rail.get("active_id")
    assert "current" in rail["progress"] and "target" in rail["progress"]
    assert isinstance(rail.get("reward"), dict)


def test_rail_does_not_advance_on_repeated_reads_only_on_world_change(tmp_path: Path):
    wd = tmp_path / "gw"
    _setup(wd)
    a1 = build_quest_rail(str(wd), player_id="p1").get("active_id")
    a2 = build_quest_rail(str(wd), player_id="p1").get("active_id")
    assert a1 == a2, "rail must not advance just from being read/clicked (no fake UI advance)"


def test_rail_advances_when_world_state_satisfies_condition(tmp_path: Path):
    wd = tmp_path / "gw"
    _setup(wd)
    assert not _farm_quest_done(wd), "farm quest should start incomplete"
    vid = _village_id(wd)
    # Real action: build a farm, then tick until the BUILDING_LEVEL condition is satisfied.
    write_command(str(wd), player_id="p1", command_type="VILLAGE_BUILD_START",
                  payload={"building": "farm", "village_id": vid}, client_request_id="bf")
    run(str(wd), contract_path=_contract(), ticks=12)
    assert _farm_quest_done(wd), "farm quest must complete from real BUILDING_LEVEL world state"


def test_farm_quest_completes_when_only_crop_field_built(tmp_path: Path):
    """Village ring slots use crop_field; quest condition asks for farm — aliases must match."""
    from game.mvp.quests_v1 import building_level

    assert building_level({"crop_field": 1}, "farm") == 1
    assert building_level({"farm": 1}, "crop_field") == 1
    wd = tmp_path / "gw"
    _setup(wd)
    vid = _village_id(wd)
    write_command(str(wd), player_id="p1", command_type="VILLAGE_BUILD_START",
                  payload={"building": "crop_field", "village_id": vid}, client_request_id="cf")
    run(str(wd), contract_path=_contract(), ticks=12)
    assert _farm_quest_done(wd), "crop_field Lv1 must satisfy t2_build_farm"
