"""Patch 684 — Proof Registry tests."""
from __future__ import annotations
import pytest
from pathlib import Path
from tools.proof_registry_v1 import run_registry, build_registry


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    rp = tmp_path_factory.mktemp("proof_reg_683") / "registry.json"
    return run_registry(report_path=rp)


def test_proof_registry_schema_correct_v1(_result):
    assert _result.get("schema") == "proof_registry_v1"


def test_proof_registry_has_entries_v1(_result):
    assert isinstance(_result.get("entries"), list)


def test_proof_registry_total_files_int_v1(_result):
    assert isinstance(_result.get("total_files"), int)
    assert _result["total_files"] >= 0


def test_proof_registry_reports_dir_scanned_v1():
    ROOT = Path(__file__).resolve().parents[1]
    assert (ROOT / "reports").exists(), "reports/ dir must exist"


def test_proof_registry_entries_have_required_fields_v1(_result):
    for entry in _result.get("entries", []):
        assert "file" in entry
        assert "size" in entry
        assert "sha256_prefix" in entry


def test_proof_registry_key_proofs_list_v1(_result):
    assert isinstance(_result.get("key_proofs"), list)


def test_proof_registry_no_negative_counts_v1(_result):
    assert _result["ok_count"] >= 0
    assert _result["fail_count"] >= 0
    assert _result["key_proofs_found"] >= 0
