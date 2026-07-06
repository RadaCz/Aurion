"""Patch 682 — Cockpit Adapter tests."""
from __future__ import annotations
import pytest
from pathlib import Path
from tools.cockpit_adapter_v1 import run_adapter


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    rp = tmp_path_factory.mktemp("cockpit_681") / "cockpit_status.json"
    return run_adapter(report_path=rp)


def test_cockpit_schema_correct_v1(_result):
    assert _result.get("schema") == "cockpit_status_v1"


def test_cockpit_has_game_layer_v1(_result):
    assert "game" in _result
    assert _result["game"]["layer"] == "game"


def test_cockpit_has_studio_layer_v1(_result):
    assert "studio" in _result
    assert _result["studio"]["catalog_ok"], "Studio catalog not OK"


def test_cockpit_has_portal_layer_v1(_result):
    assert "portal" in _result
    assert _result["portal"]["index_ok"], "Portal index.html missing"


def test_cockpit_portal_has_proof_hub_v1(_result):
    assert _result["portal"]["proof_hub_ok"], "Portal proof hub missing"


def test_cockpit_portal_has_quick_start_v1(_result):
    assert _result["portal"]["quick_start_ok"], "Portal quick start section missing"


def test_cockpit_studio_has_all_ui_pages_v1(_result):
    missing = _result["studio"].get("missing_pages", [])
    assert missing == [], f"Studio UI pages missing: {missing}"


def test_cockpit_studio_admin_exists_v1(_result):
    assert _result["studio"]["admin_exists"], "Studio admin.html missing"


def test_cockpit_has_gates_v1(_result):
    assert "gates" in _result
    assert "closed_alpha_gate_ok" in _result["gates"]
    assert "game_mvp_matrix_ok" in _result["gates"]
    assert "studio_saas_matrix_ok" in _result["gates"]


def test_cockpit_all_layers_ok_v1(_result):
    assert _result["ok"], (
        f"game={_result['game']['ok']} "
        f"studio={_result['studio']['ok']} "
        f"portal={_result['portal']['ok']}"
    )
