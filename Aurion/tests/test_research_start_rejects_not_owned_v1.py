from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick


def test_research_start_rejected_when_not_owned_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    seed_demo(str(wd))

    # tg_2 attempts to research in tg_1's village
    write_command(
        str(wd),
        "tg_2",
        "RESEARCH_START",
        {"village_id": "v_001", "research_key": "industry_1"},
        client_request_id="r1",
    )
    run_tick(str(wd), contract_path=str(contract))

    events = (wd / "events.jsonl").read_text(encoding="utf-8")
    assert "COMMAND_REJECTED" in events
    assert "research_not_owned" in events
