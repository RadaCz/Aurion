from __future__ import annotations

import json
from pathlib import Path


def test_studio_full_order_e2e_proof_green_from_clean_workroot_v1(tmp_path: Path) -> None:
    """A clean work_root must be able to produce a green Studio FULL order E2E proof without manual steps."""

    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"

    from tools.studio_full_order_e2e_proof import export_studio_full_order_e2e_proof

    p = export_studio_full_order_e2e_proof(repo_root=repo_root, work_root=work_root, seed=1)
    o = json.loads(p.read_text(encoding="utf-8"))

    assert o.get("schema") == "studio_full_order_e2e_proof_v1"
    assert bool(o.get("ok")) is True
