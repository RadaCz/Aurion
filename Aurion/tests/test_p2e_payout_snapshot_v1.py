from __future__ import annotations

import json
from pathlib import Path

import pytest

from aurion_core.canonical_json import canonical_hash
from game.mvp.season_v1 import write_season_end_export
from game.mvp.tick_runner import init_workdir, run_tick


def _write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


@pytest.mark.determinism
def test_p2e_payout_snapshot_written_and_proved(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=2)

    # Enable season lock + P2E payout (both are ops-only artifacts).
    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    params["season_lock_enabled"] = 1
    params["p2e_payout_enabled"] = 1
    params["p2e_payout_units_winner"] = 10
    params["p2e_payout_units_runner_up"] = 3
    params["p2e_payout_top_n"] = 0
    world["params"] = params
    _write_json(wd / "world.json", world)

    # Ensure season ends quickly.
    _write_json(wd / "world_config.json", {"season": {"auto_freeze": True}})
    sr = json.loads((wd / "season_ruleset.json").read_text(encoding="utf-8"))
    sr["length_ticks"] = 2
    _write_json(wd / "season_ruleset.json", sr)

    # Tick 0 -> 1 should create the season lock proof.
    run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
    # Tick 1 -> 2 should end season (tick limit) and freeze.
    run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

    # Write end export (this calls payout writer).
    res = write_season_end_export(str(wd))
    assert bool(res.get("ok"))
    export_name = str(res.get("export") or "")
    assert export_name.endswith(".json")

    # Payout snapshot exists and proof hash matches.
    world2 = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    sid = str((world2.get("season") or {}).get("season_id") or "S1")
    snap_path = wd / "ops" / f"p2e_payout_snapshot_{sid}_v1.json"
    proof_path = wd / "ops" / f"p2e_payout_snapshot_proof_{sid}_v1.json"
    assert snap_path.exists()
    assert proof_path.exists()

    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    proof = json.loads(proof_path.read_text(encoding="utf-8"))
    assert proof.get("schema") == "p2e_payout_snapshot_proof_v1"
    assert proof.get("season_id") == sid
    assert proof.get("hash") == canonical_hash(snap)
