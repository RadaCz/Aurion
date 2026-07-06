from __future__ import annotations

from pathlib import Path

from tools.retention_hook_gate_v1 import _run_gate as run_retention_hook_gate


def test_retention_hook_gate_passes_v1(tmp_path: Path) -> None:
    doc = run_retention_hook_gate(workdir=tmp_path / "retention")
    assert doc["schema"] == "retention_hook_gate_v1"
    assert doc["verdict"] == "RETENTION_HOOK_PASS"
    assert doc["ok"] is True
    assert doc["failed"] == []
