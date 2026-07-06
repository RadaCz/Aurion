from __future__ import annotations

from pathlib import Path

from tools.social_surface_gate_v1 import run_social_surface_gate


def test_social_surface_gate_passes_v1(tmp_path: Path) -> None:
    doc = run_social_surface_gate(workdir=tmp_path / "gate")
    assert doc["schema"] == "social_surface_gate_v1"
    assert doc["verdict"] == "SOCIAL_SURFACE_PASS"
    assert doc["ok"] is True
    assert doc["failed"] == []
    assert doc["rank_before"] == 2
    assert doc["rank_after"] == 1
