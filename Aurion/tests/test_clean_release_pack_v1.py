"""Patches 796/797 — Clean Release Pack tests."""
from __future__ import annotations
import pytest
from pathlib import Path
from tools.clean_release_pack_v1 import build_pack_manifest, _excluded


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    rp = tmp_path_factory.mktemp("pack_796") / "r.json"
    return build_pack_manifest(report_path=rp)


def test_pack_verdict_pass_v1(_result):
    assert _result["verdict"] == "CLEAN_PACK_PASS", (
        f"missing={_result['missing_required']} leaked={_result['leaked_junk']}")


def test_pack_no_missing_required_v1(_result):
    assert _result["missing_required"] == []


def test_pack_no_leaked_junk_v1(_result):
    assert _result["leaked_junk"] == []


def test_pack_has_files_v1(_result):
    assert _result["included_count"] >= 100


def test_pack_excludes_caches_v1():
    assert _excluded(Path("foo/__pycache__/bar.pyc"))
    assert _excluded(Path(".venv/lib/x.py"))
    assert _excluded(Path("tmp/demo_x.json"))
    assert _excluded(Path("module.pyc"))
    assert not _excluded(Path("tools/clean_release_pack_v1.py"))
    assert not _excluded(Path("reports/KNOWN_LIMITATIONS_ALPHA.md"))
