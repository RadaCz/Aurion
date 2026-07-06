"""Patch 755 — Portal No-Dead-Link Gate tests."""
from __future__ import annotations
import pytest
from tools.portal_no_dead_link_gate_v1 import run_gate, _is_checkable


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    rp = tmp_path_factory.mktemp("ndl_755") / "r.json"
    return run_gate(report_path=rp)


def test_ndl_pages_found_v1(_result):
    assert _result["pages"] >= 1


def test_ndl_no_dead_links_v1(_result):
    assert _result["ok"], f"dead links: {_result['dead_links']}"


def test_ndl_checked_some_links_v1(_result):
    assert _result["links_checked"] >= 1


def test_ndl_skips_runtime_and_external_v1():
    assert not _is_checkable("http://127.0.0.1:8098/api/health")
    assert not _is_checkable("/api/game/export")
    assert not _is_checkable("#anchor")
    assert not _is_checkable("/game/")
    assert _is_checkable("/reports/KNOWN_LIMITATIONS_ALPHA.md")
    assert _is_checkable("./proofs.html")
