from __future__ import annotations

import json
from pathlib import Path

from aurion_core.schema_registry import validate_doc
from game.mvp.tick_runner import init_workdir, run_tick


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_season_schema_valid(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=10)
    ss = json.loads((wd / "season_state.json").read_text(encoding="utf-8"))
    sr = json.loads((wd / "season_ruleset.json").read_text(encoding="utf-8"))
    validate_doc("season_state.json", ss)
    validate_doc("season_ruleset.json", sr)


def test_season_end_by_tick(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=2)
    _write(wd / "world_config.json", {"season": {"auto_freeze": True}})
    sr = json.loads((wd / "season_ruleset.json").read_text(encoding="utf-8"))
    sr["length_ticks"] = 2
    _write(wd / "season_ruleset.json", sr)

    run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
    run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

    ss = json.loads((wd / "season_state.json").read_text(encoding="utf-8"))
    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    assert ss.get("phase") == "ENDED"
    assert ss.get("end_reason") == "tick_limit"
    assert bool(world.get("frozen"))


def test_season_end_by_dominance(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    from game.mvp.demo_seed import seed_demo
    seed_demo(str(wd))
    sr = json.loads((wd / "season_ruleset.json").read_text(encoding="utf-8"))
    sr["dominance_target"] = 1
    _write(wd / "season_ruleset.json", sr)

    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    v = vdoc.get("villages", {}).get("v_001")
    v.setdefault("resources", {})
    v["resources"]["wood"] = 10
    _write(wd / "villages.json", vdoc)

    run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
    ss = json.loads((wd / "season_state.json").read_text(encoding="utf-8"))
    assert ss.get("end_reason") == "dominance"


def test_season_end_by_dao_vote(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=10)
    sr = json.loads((wd / "season_ruleset.json").read_text(encoding="utf-8"))
    sr["allowed_end_window_ticks"] = 10
    _write(wd / "season_ruleset.json", sr)

    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    gov = world.get("governance") if isinstance(world.get("governance"), dict) else {"accepted_proposals": []}
    gov["accepted_proposals"] = [{"proposal_id": "p1", "type": "END_SEASON"}]
    world["governance"] = gov
    _write(wd / "world.json", world)

    run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
    ss = json.loads((wd / "season_state.json").read_text(encoding="utf-8"))
    assert ss.get("end_reason") == "dao_vote"
