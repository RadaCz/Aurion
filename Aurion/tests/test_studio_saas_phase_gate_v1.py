"""Patch 673 — Studio SaaS Phase Gate: all 661-672 artifacts are in place."""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_saas_phase_studio_saas_contract_tool_exists_v1():
    assert (ROOT / "tools" / "studio_saas_contract_v1.py").exists()


def test_saas_phase_admin_html_exists_v1():
    assert (ROOT / "studio" / "ui" / "admin.html").exists()


def test_saas_phase_payment_stub_contract_tool_exists_v1():
    assert (ROOT / "tools" / "studio_payment_stub_contract_v1.py").exists()


def test_saas_phase_studio_saas_matrix_tool_exists_v1():
    assert (ROOT / "tools" / "studio_saas_matrix_v1.py").exists()


def test_saas_phase_run_cmd_exists_v1():
    assert (ROOT / "cmd_legacy" / "RUN_STUDIO_SAAS_MATRIX.cmd").exists()


def test_saas_phase_catalog_has_featured_product_v1():
    import json
    catalog = json.loads((ROOT / "studio" / "catalog_v1.json").read_text(encoding="utf-8"))
    featured = [p for p in catalog.get("products", []) if p.get("featured")]
    assert len(featured) >= 1, "No featured product in catalog"


def test_saas_phase_catalog_products_have_pricing_v1():
    import json
    catalog = json.loads((ROOT / "studio" / "catalog_v1.json").read_text(encoding="utf-8"))
    for p in catalog.get("products", []):
        assert "price_demo" in p, f"Product {p.get('id')} missing price_demo"
        assert "price_full" in p, f"Product {p.get('id')} missing price_full"


def test_saas_phase_studio_ui_pages_complete_v1():
    ui = ROOT / "studio" / "ui"
    for page in ("index.html", "products.html", "orders.html", "receipt.html", "admin.html"):
        assert (ui / page).exists(), f"Missing studio UI page: {page}"


def test_saas_phase_mvp_order_flow_exists_v1():
    assert (ROOT / "studio" / "mvp_order_flow_v1.py").exists()
