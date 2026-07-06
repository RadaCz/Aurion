from __future__ import annotations

import json
from pathlib import Path


def test_studio_full_order_proofs_green_from_clean_workroot_v1(tmp_path: Path) -> None:
    """Studio FULL order lane should be reproducible (no manual steps) in a clean work_root."""

    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"

    from tools.studio_commerce_proof import export_studio_commerce_proof
    from tools.studio_full_order_e2e_proof import export_studio_full_order_e2e_proof

    p1 = export_studio_commerce_proof(repo_root=repo_root, work_root=work_root, seed=1)
    p2 = export_studio_full_order_e2e_proof(repo_root=repo_root, work_root=work_root, seed=1)

    o1 = json.loads(p1.read_text(encoding="utf-8"))
    o2 = json.loads(p2.read_text(encoding="utf-8"))

    assert o1.get("schema") == "studio_commerce_proof_v1"
    assert bool(o1.get("ok")) is True

    assert o2.get("schema") == "studio_full_order_e2e_proof_v1"
    assert bool(o2.get("ok")) is True

    # Sanity: same order_id across the two proof reports.
    assert str(o2.get("order_id")) == str(o1.get("order_id"))
