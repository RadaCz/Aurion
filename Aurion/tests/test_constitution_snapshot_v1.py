from __future__ import annotations

import json
from pathlib import Path

import pytest


def _read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


@pytest.mark.determinism
def test_constitution_snapshot_written_when_enabled(tmp_path: Path) -> None:
    from game.mvp.tick_runner import init_workdir, run
    from aurion_core.canonical_json import canonical_dump, canonical_hash

    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    # Enable snapshot via world.params.
    w = _read_json(wd / "world.json")
    assert isinstance(w, dict)
    params = w.get("params") if isinstance(w.get("params"), dict) else {}
    params["constitution_snapshot_enabled"] = 1
    w["params"] = params
    with (wd / "world.json").open("w", encoding="utf-8", newline="\n") as f:
        canonical_dump(w, f)

    contract_path = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"
    run(str(wd), contract_path=str(contract_path), ticks=1)

    snap = wd / "ops" / "constitution_snapshot_S1.json"
    proof = wd / "ops" / "constitution_snapshot_proof_S1.json"
    assert snap.exists()
    assert proof.exists()

    snap_obj = _read_json(snap)
    proof_obj = _read_json(proof)
    assert proof_obj.get("hash") == canonical_hash(snap_obj)


def test_constitution_snapshot_not_written_by_default(tmp_path: Path) -> None:
    from game.mvp.tick_runner import init_workdir, run

    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract_path = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"
    run(str(wd), contract_path=str(contract_path), ticks=1)

    assert not (wd / "ops" / "constitution_snapshot_S1.json").exists()
