"""Patch 752 — Alpha Build Metadata tests."""
from __future__ import annotations
import pytest
from tools.alpha_build_metadata_v1 import build_metadata, _latest_version


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    rp = tmp_path_factory.mktemp("meta_752") / "r.json"
    return build_metadata(report_path=rp)


def test_meta_schema_v1(_result):
    assert _result["schema"] == "alpha_build_metadata_v1"


def test_meta_has_version_v1(_result):
    assert _result["version"].startswith("v")
    assert _result["version"] == _latest_version()


def test_meta_has_build_label_v1(_result):
    assert "closed-alpha" in _result["build_label"]


def test_meta_test_count_positive_v1(_result):
    assert _result["test_count"] >= 1
    assert _result["test_files"] >= 1


def test_meta_has_gate_verdicts_v1(_result):
    assert "gate_verdicts" in _result
    assert "closed_alpha_gate" in _result["gate_verdicts"]
    assert "game_mvp_matrix" in _result["gate_verdicts"]
