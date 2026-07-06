from __future__ import annotations

from pathlib import Path

from tools.game_gear_drop_tables_proof import build_game_gear_drop_tables_proof


def test_gear_drop_tables_proof_ok_v1() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    proof = build_game_gear_drop_tables_proof(repo_root=repo_root)
    assert isinstance(proof, dict)
    assert proof.get("schema") == "game_gear_drop_tables_proof_v1"
    assert proof.get("ok") is True
    assert int(proof.get("violations_total") or 0) == 0
