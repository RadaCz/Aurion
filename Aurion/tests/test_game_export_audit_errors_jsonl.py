"""Test game export audit error logging (GAME EXPORT HARDENING V1.2.1)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.t0]

from game.mvp.product_exports_v1 import export_game_product_artifacts_v1


@pytest.mark.smoke
def test_game_export_audit_errors_jsonl(tmp_path: Path) -> None:
    """Test that export errors are logged to audit JSONL."""
    repo_root = tmp_path / "repo"
    workdir = tmp_path / "workdir"
    repo_root.mkdir()
    workdir.mkdir()
    
    # Create invalid world.json (will cause JSON decode error)
    (workdir / "world.json").write_text("invalid json {", encoding="utf-8")
    
    # Export (should fail on tick_snapshot.json)
    result = export_game_product_artifacts_v1(repo_root=str(repo_root), workdir=str(workdir))
    
    # Verify errors in result
    assert len(result["errors"]) > 0, "Should have errors"
    
    # Verify audit log exists
    audit_path = workdir / "ops" / "game_export_errors.jsonl"
    assert audit_path.exists(), "Audit log should exist"
    
    # Verify audit log contains error entry
    audit_lines = [ln.strip() for ln in audit_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(audit_lines) > 0, "Audit log should contain error entries"
    
    # Verify audit entry structure
    audit_entry = json.loads(audit_lines[0])
    assert "code" in audit_entry
    assert "error" in audit_entry
    assert "artifact" in audit_entry
    assert "tick" in audit_entry
    assert audit_entry["code"] in ("TICK_SNAPSHOT_EXPORT_FAIL", "ECONOMY_SNAPSHOT_EXPORT_FAIL", "SEASON_EXPORT_FAIL", "DIAGNOSTICS_EXPORT_FAIL")
    assert audit_entry["artifact"] in ("tick_snapshot.json", "economy_snapshot.json", "season_export.json", "diagnostics.json")
    
    # Verify no time/uuid fields
    assert "time" not in audit_entry
    assert "timestamp" not in audit_entry
    assert "uuid" not in audit_entry
    assert "id" not in audit_entry


def test_game_export_audit_multiple_errors(tmp_path: Path) -> None:
    """Test that multiple export errors are all logged."""
    repo_root = tmp_path / "repo"
    workdir = tmp_path / "workdir"
    repo_root.mkdir()
    workdir.mkdir()
    
    # Create invalid files
    (workdir / "world.json").write_text("invalid", encoding="utf-8")
    (workdir / "villages.json").write_text("invalid", encoding="utf-8")
    
    # Export
    result = export_game_product_artifacts_v1(repo_root=str(repo_root), workdir=str(workdir))
    
    # Verify multiple errors
    assert len(result["errors"]) >= 2, "Should have multiple errors"
    
    # Verify audit log has multiple entries
    audit_path = workdir / "ops" / "game_export_errors.jsonl"
    assert audit_path.exists()
    
    audit_lines = [ln.strip() for ln in audit_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(audit_lines) >= 2, "Should have multiple audit entries"
