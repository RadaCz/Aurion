from __future__ import annotations

from pathlib import Path

from tools.building_catalog_proof import export_building_catalog_proof


def test_building_catalog_proof_ok(tmp_path: Path) -> None:
    export_building_catalog_proof(work_root=tmp_path)
    out = tmp_path / "reports" / "building_catalog_proof.json"
    assert out.exists()
    txt = out.read_text(encoding="utf-8")
    assert "\"schema\":\"building_catalog_proof_v1\"" in txt
    assert "\"ok\":true" in txt
