"""Patch 760 — Unified Product Alpha Gate tests."""
from __future__ import annotations
import pytest
from tests._helpers.cmd_text import read_root_cmd, root_cmd_exists
from tools.unified_product_alpha_gate_v1 import run_gate


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("upa_760")
    return run_gate(workdir=wd / "runs", report_path=wd / "gate.json")


def _s(r):
    return {x["name"]: x for x in r["steps"]}


def test_upa_game_alpha_depth_v1(_result):
    assert _s(_result)["game_alpha_depth_730"]["ok"], _s(_result)["game_alpha_depth_730"]["detail"]


def test_upa_studio_alpha_v1(_result):
    assert _s(_result)["studio_alpha_745"]["ok"], _s(_result)["studio_alpha_745"]["detail"]


def test_upa_cockpit_all_layers_v1(_result):
    assert _s(_result)["cockpit_all_layers_681"]["ok"], _s(_result)["cockpit_all_layers_681"]["detail"]


def test_upa_proof_registry_v1(_result):
    assert _s(_result)["proof_registry_683"]["ok"], _s(_result)["proof_registry_683"]["detail"]


def test_upa_portal_no_dead_links_v1(_result):
    assert _s(_result)["portal_no_dead_links_755"]["ok"], _s(_result)["portal_no_dead_links_755"]["detail"]


def test_upa_known_limitations_sync_v1(_result):
    assert _s(_result)["known_limitations_sync_758"]["ok"], _s(_result)["known_limitations_sync_758"]["detail"]


def test_upa_build_metadata_v1(_result):
    assert _s(_result)["alpha_build_metadata_752"]["ok"], _s(_result)["alpha_build_metadata_752"]["detail"]


def test_upa_verdict_pass_v1(_result):
    assert _result["verdict"] == "UNIFIED_PRODUCT_ALPHA_PASS", f"failed={_result['failed_steps']}"


def test_upa_cmd_launcher_exists_v1():
    assert root_cmd_exists("RUN_UNIFIED_PRODUCT_ALPHA_GATE.cmd")
    assert "unified_product_alpha_gate_v1.py" in read_root_cmd("RUN_UNIFIED_PRODUCT_ALPHA_GATE.cmd")
