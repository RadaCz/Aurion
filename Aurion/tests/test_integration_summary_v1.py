"""Patch 696 — Full Integration Summary: all key artifacts exist (631-695)."""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


# --- Patch 631-640: Closed Alpha Candidate ---

def test_integration_beta_readiness_matrix_tool_v1():
    assert (ROOT / "tools" / "beta_readiness_matrix_v1.py").exists()


def test_integration_product_demo_tool_v1():
    assert (ROOT / "tools" / "product_demo_runner_v2.py").exists()


def test_integration_closed_alpha_gate_tool_v1():
    assert (ROOT / "tools" / "closed_alpha_gate_v1.py").exists()


def test_integration_reset_demo_state_tool_v1():
    assert (ROOT / "tools" / "reset_demo_state_v1.py").exists()


def test_integration_closed_alpha_evidence_tool_v1():
    assert (ROOT / "tools" / "closed_alpha_evidence_pack_v1.py").exists()


# --- Patch 641-650: Game MVP Depth ---

def test_integration_all_game_mvp_contracts_exist_v1():
    contracts = [
        "village_loop_contract_v1.py",
        "research_basic_contract_v1.py",
        "crafting_shards_contract_v1.py",
        "hero_basic_contract_v1.py",
        "gear_squad_contract_v1.py",
        "pve_dungeon_v2_contract_v1.py",
        "pvp_basic_contract_v1.py",
        "mafia_basic_contract_v1.py",
        "dao_basic_contract_v1.py",
    ]
    missing = [c for c in contracts if not (ROOT / "tools" / c).exists()]
    assert missing == [], f"Missing game contracts: {missing}"


def test_integration_game_mvp_matrix_tool_v1():
    assert (ROOT / "tools" / "game_mvp_matrix_v1.py").exists()


# --- Patch 651-660: Polish ---

def test_integration_portal_has_quick_start_v1():
    html = (ROOT / "aurion_web" / "index.html").read_text(encoding="utf-8")
    assert "Play Now" in html and "/game/?autostart=1" in html


def test_integration_copy_clarity_check_tool_v1():
    assert (ROOT / "tools" / "copy_clarity_check_v1.py").exists()


def test_integration_report_md_quality_tool_v1():
    assert (ROOT / "tools" / "report_md_quality_v1.py").exists()


# --- Patch 661-680: Studio SaaS ---

def test_integration_studio_saas_contract_tool_v1():
    assert (ROOT / "tools" / "studio_saas_contract_v1.py").exists()


def test_integration_studio_admin_html_v1():
    assert (ROOT / "studio" / "ui" / "admin.html").exists()


def test_integration_studio_payment_stub_contract_tool_v1():
    assert (ROOT / "tools" / "studio_payment_stub_contract_v1.py").exists()


def test_integration_studio_saas_matrix_tool_v1():
    assert (ROOT / "tools" / "studio_saas_matrix_v1.py").exists()


# --- Patch 681-695: Integration ---

def test_integration_cockpit_adapter_tool_v1():
    assert (ROOT / "tools" / "cockpit_adapter_v1.py").exists()


def test_integration_proof_registry_tool_v1():
    assert (ROOT / "tools" / "proof_registry_v1.py").exists()


def test_integration_layer_separation_tool_v1():
    assert (ROOT / "tools" / "layer_separation_check_v1.py").exists()


def test_integration_alpha_evidence_dashboard_v1():
    assert (ROOT / "aurion_web" / "status" / "alpha_evidence.html").exists()


def test_integration_closed_alpha_1_gate_tool_v1():
    assert (ROOT / "tools" / "closed_alpha_1_gate_v1.py").exists()


def test_integration_human_demo_script_tool_v1():
    assert (ROOT / "tools" / "human_demo_script_v1.py").exists()


# --- CMD launchers ---

def test_integration_run_cmds_exist_v1():
    cmds = [
        "RUN_AURION_PRODUCT_DEMO.cmd",
        "RUN_RESET_DEMO_STATE.cmd",
        "RUN_CLOSED_ALPHA_GATE.cmd",
        "RUN_GAME_MVP_MATRIX.cmd",
        "RUN_STUDIO_SAAS_MATRIX.cmd",
        "RUN_CLOSED_ALPHA_1.cmd",
    ]
    missing = [c for c in cmds if not (ROOT / c).exists()]
    assert missing == [], f"Missing CMD launchers: {missing}"


# --- Portal completeness ---

def test_integration_portal_limitations_no_public_launch_v1():
    html = (ROOT / "aurion_web" / "index.html").read_text(encoding="utf-8")
    assert "No public launch" in html


def test_integration_portal_has_evidence_link_v1():
    status = (ROOT / "aurion_web" / "status" / "index.html").read_text(encoding="utf-8")
    assert "alpha_evidence.html" in status
