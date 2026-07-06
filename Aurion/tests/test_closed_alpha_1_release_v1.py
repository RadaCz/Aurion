"""Patch 698 — Closed Alpha 1 Release gate: verifies all integration artifacts are in place."""
from __future__ import annotations
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]


def test_ca1_release_portal_pages_complete_v1():
    pages = [
        ROOT / "aurion_web" / "index.html",
        ROOT / "aurion_web" / "status" / "index.html",
        ROOT / "aurion_web" / "status" / "proofs.html",
        ROOT / "aurion_web" / "status" / "alpha_evidence.html",
    ]
    missing = [str(p) for p in pages if not p.exists()]
    assert missing == [], f"Portal pages missing: {missing}"


def test_ca1_release_studio_pages_complete_v1():
    pages = ["index.html", "products.html", "orders.html", "receipt.html", "admin.html"]
    missing = [p for p in pages if not (ROOT / "studio" / "ui" / p).exists()]
    assert missing == [], f"Studio pages missing: {missing}"


def test_ca1_release_catalog_has_products_v1():
    cat = json.loads((ROOT / "studio" / "catalog_v1.json").read_text(encoding="utf-8"))
    assert len(cat.get("products", [])) >= 1


def test_ca1_release_key_tools_exist_v1():
    tools = [
        "beta_readiness_matrix_v1.py",
        "product_demo_runner_v2.py",
        "closed_alpha_gate_v1.py",
        "game_mvp_matrix_v1.py",
        "studio_saas_matrix_v1.py",
        "cockpit_adapter_v1.py",
        "proof_registry_v1.py",
        "layer_separation_check_v1.py",
        "closed_alpha_1_gate_v1.py",
        "human_demo_script_v1.py",
    ]
    missing = [t for t in tools if not (ROOT / "tools" / t).exists()]
    assert missing == [], f"Key tools missing: {missing}"


def test_ca1_release_portal_is_first_timer_ready_v1():
    html = (ROOT / "aurion_web" / "index.html").read_text(encoding="utf-8")
    assert "Play Now" in html and "/game/?autostart=1" in html, "Missing one-click player start"
    assert "limitationsSection" in html, "Missing limitations section"
    status = (ROOT / "aurion_web" / "status" / "index.html").read_text(encoding="utf-8")
    assert "alpha_evidence.html" in status, "Evidence dashboard not reachable from Status"


def test_ca1_release_game_has_all_nine_systems_v1():
    systems = [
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
    missing = [s for s in systems if not (ROOT / "tools" / s).exists()]
    assert missing == [], f"Game system contracts missing: {missing}"


def test_ca1_release_cmd_launchers_complete_v1():
    cmds = [
        "RUN_AURION_PRODUCT_DEMO.cmd",
        "RUN_RESET_DEMO_STATE.cmd",
        "RUN_CLOSED_ALPHA_GATE.cmd",
        "RUN_GAME_MVP_MATRIX.cmd",
        "RUN_STUDIO_SAAS_MATRIX.cmd",
        "RUN_CLOSED_ALPHA_1.cmd",
    ]
    missing = [c for c in cmds if not (ROOT / c).exists()]
    assert missing == [], f"CMD launchers missing: {missing}"
