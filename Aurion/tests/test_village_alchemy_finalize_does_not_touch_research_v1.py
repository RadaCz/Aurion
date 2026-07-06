import json
from pathlib import Path

from game.mvp.tick_runner import _process_village_alchemy_jobs, init_workdir
from game.mvp.demo_seed import seed_demo


def test_village_alchemy_finalize_does_not_touch_research_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))

    # Ensure tg_1 is on village tile so RESEARCH_START can pass gates.
    players = json.loads((wd / "players.json").read_text(encoding="utf-8"))
    p = (players.get("players") or {}).get("tg_1")
    assert isinstance(p, dict)
    p["x"] = 5
    p["y"] = 5
    (wd / "players.json").write_text(json.dumps(players, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v = (vdoc.get("villages") or {}).get("v_001")
    assert isinstance(v, dict)

    # Inject an active research job. Alchemy processor must not touch it.
    v["research"] = {
        "schema": "research_state_v1",
        "active": True,
        "research_key": "industry_1",
        "start_tick": 10,
        "finish_tick": 12,
        "source_tx_id": "tx_rs_2",
    }
    finish_tick = 12

    # Set world tick to the research finish tick. Alchemy processor MUST NOT finalize research.
    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    world["tick"] = finish_tick

    evs = []
    _process_village_alchemy_jobs(world, vdoc, lambda e: evs.append(e), workdir=str(wd), repo_root=Path(__file__).resolve().parents[1])

    rs2 = (vdoc.get("villages") or {}).get("v_001", {}).get("research")
    assert isinstance(rs2, dict)
    assert bool(rs2.get("active")) is True

    rep = wd / "reports" / f"research_finish_v_001_industry_1_{finish_tick}.json"
    assert not rep.exists(), "alchemy processor must not write research finish reports"
