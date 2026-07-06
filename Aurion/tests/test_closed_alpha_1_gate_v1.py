"""Patch 692 — Closed Alpha 1 Gate tests."""
from __future__ import annotations
import pytest
from tools.closed_alpha_1_gate_v1 import run_gate


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("ca1_691")
    rp = wd / "closed_alpha_1_gate.json"
    return run_gate(workdir=wd / "runs", report_path=rp)


def test_ca1_gate_schema_correct_v1(_result):
    assert _result.get("schema") == "closed_alpha_1_gate_v1"


def test_ca1_gate_cockpit_ok_v1(_result):
    steps = {s["name"]: s for s in _result["steps"]}
    assert steps["cockpit_all_layers_ok"]["ok"], steps["cockpit_all_layers_ok"]["detail"]


def test_ca1_gate_proof_registry_runs_v1(_result):
    steps = {s["name"]: s for s in _result["steps"]}
    assert steps["proof_registry_runs"]["ok"], steps["proof_registry_runs"]["detail"]


def test_ca1_gate_layer_separation_ok_v1(_result):
    steps = {s["name"]: s for s in _result["steps"]}
    assert steps["layer_separation_ok"]["ok"], steps["layer_separation_ok"]["detail"]


def test_ca1_gate_portal_completeness_ok_v1(_result):
    steps = {s["name"]: s for s in _result["steps"]}
    assert steps["portal_completeness_ok"]["ok"], steps["portal_completeness_ok"]["detail"]


def test_ca1_gate_studio_saas_completeness_ok_v1(_result):
    steps = {s["name"]: s for s in _result["steps"]}
    assert steps["studio_saas_completeness_ok"]["ok"], steps["studio_saas_completeness_ok"]["detail"]


def test_ca1_gate_game_mvp_depth_tools_exist_v1(_result):
    steps = {s["name"]: s for s in _result["steps"]}
    assert steps["game_mvp_depth_tools_exist"]["ok"], steps["game_mvp_depth_tools_exist"]["detail"]


def test_ca1_gate_all_pass_v1(_result):
    assert _result["ok"], f"failed={_result['failed_steps']}"
