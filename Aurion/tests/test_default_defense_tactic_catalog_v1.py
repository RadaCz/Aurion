import json

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick


def test_set_default_defense_tactic_accepts_catalog_defense_tactic_v1(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # Ensure player exists in truth.
    write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    run_tick(str(wd), contract_path=str(contract))

    # Pick a defense-tagged tactic from tactics catalog.
    write_command(
        str(wd),
        "tg_1",
        "SET_DEFAULT_DEFENSE_TACTIC",
        {"tactic": "PIKE_WALL"},
        client_request_id="set_def_pike",
    )
    run_tick(str(wd), contract_path=str(contract))

    players = json.loads((wd / "players.json").read_text(encoding="utf-8"))
    pobj = (players.get("players") or {}).get("tg_1") or {}
    assert pobj.get("default_defense_tactic") == "PIKE_WALL"


def test_set_default_defense_tactic_rejects_attack_only_tactic_v1(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    run_tick(str(wd), contract_path=str(contract))

    # ASSASSIN_STRIKE is attack-tagged -> must reject for defense default.
    write_command(
        str(wd),
        "tg_1",
        "SET_DEFAULT_DEFENSE_TACTIC",
        {"tactic": "ASSASSIN_STRIKE"},
        client_request_id="set_def_bad",
    )
    run_tick(str(wd), contract_path=str(contract))

    events = (wd / "events.jsonl").read_text(encoding="utf-8")
    assert "COMMAND_REJECTED" in events
    assert "invalid_tactic" in events
