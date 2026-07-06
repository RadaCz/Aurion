"""Patch 703 — Alpha State Reset v2 tests."""
from __future__ import annotations
import pytest
from pathlib import Path
from tests._helpers.cmd_text import read_root_cmd, root_cmd_exists
from tools.reset_alpha_state_v2 import reset_alpha_state, _is_safe_to_delete, _SAFE_PREFIXES

ROOT = Path(__file__).resolve().parents[1]


def test_reset_alpha_tool_exists_v1():
    assert (ROOT / "tools" / "reset_alpha_state_v2.py").exists()


def test_reset_alpha_cmd_exists_v1():
    assert root_cmd_exists("RUN_RESET_ALPHA_STATE.cmd")
    assert "reset_alpha_state_v2.py" in read_root_cmd("RUN_RESET_ALPHA_STATE.cmd")


def test_reset_alpha_safe_prefixes_v1():
    assert "alpha" in _SAFE_PREFIXES
    assert "demo" in _SAFE_PREFIXES


def test_reset_alpha_never_deletes_source_dirs_v1():
    for protected in ("tests", "tools", "docs", "game", "studio", "clients", "aurion_core"):
        assert not _is_safe_to_delete(ROOT / protected), f"{protected} must never be deletable"


def test_reset_alpha_never_deletes_test_manifest_v1():
    assert not _is_safe_to_delete(ROOT / "tests" / "TEST_MANIFEST.json")


def test_reset_alpha_never_deletes_regression_ledger_v1():
    assert not _is_safe_to_delete(ROOT / "reports" / "ALPHA_REGRESSION_LEDGER.md")


def test_reset_alpha_allows_alpha_prefixed_tmp_v1():
    # an alpha-prefixed path inside tmp/ is deletable
    assert _is_safe_to_delete(ROOT / "tmp" / "alpha_runtime_x")
    assert _is_safe_to_delete(ROOT / "reports" / "demo_runtime_42")


def test_reset_alpha_rejects_non_prefixed_v1():
    assert not _is_safe_to_delete(ROOT / "reports" / "closed_alpha_evidence_638.json")
    assert not _is_safe_to_delete(ROOT / "tmp" / "important_state")


def test_reset_alpha_dry_run_does_not_error_v1():
    result = reset_alpha_state(dry_run=True)
    assert result["dry_run"] is True
    assert result["errors"] == []


def test_reset_alpha_deletes_only_matching_v1(tmp_path, monkeypatch):
    # Build a fake safe dir with mixed content and verify only alpha*/demo* go.
    import tools.reset_alpha_state_v2 as mod
    fake = tmp_path / "tmp"
    fake.mkdir()
    (fake / "alpha_run").mkdir()
    (fake / "demo_run").mkdir()
    (fake / "keep_me").mkdir()
    monkeypatch.setattr(mod, "_SAFE_DIRS", (fake,))
    result = mod.reset_alpha_state(dry_run=False)
    assert not (fake / "alpha_run").exists()
    assert not (fake / "demo_run").exists()
    assert (fake / "keep_me").exists(), "non-prefixed dir must survive"
