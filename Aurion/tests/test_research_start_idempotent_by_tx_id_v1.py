from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick


def test_research_start_is_idempotent_by_tx_id_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    seed_demo(str(wd))

    # Same tx_id twice.
    write_command(
        str(wd),
        "tg_1",
        "RESEARCH_START",
        {"village_id": "v_001", "research_key": "industry_1"},
        client_request_id="r_same",
    )
    write_command(
        str(wd),
        "tg_1",
        "RESEARCH_START",
        {"village_id": "v_001", "research_key": "industry_1"},
        client_request_id="r_same",
    )
    run_tick(str(wd), contract_path=str(contract))

    reports = sorted((wd / "reports").glob("research_start_v_001_r_same*.json"))
    assert len(reports) == 1
