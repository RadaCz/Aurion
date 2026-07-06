"""629 — Studio First Order Contract: customer can complete first Studio order."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pytestmark = [pytest.mark.slow_io, pytest.mark.studio]

_STUDIO_UI = ROOT / "studio" / "ui"
_CATALOG = ROOT / "studio" / "catalog_v1.json"


def test_studio_first_order_all_checks_pass_v1(tmp_path: Path) -> None:
    """All Studio first order checks pass: catalog → create → receipt → advance."""
    from tools.studio_first_order_contract_v1 import run_contract

    doc = run_contract(workdir=tmp_path / "wd", report_path=tmp_path / "studio.json")

    assert (tmp_path / "studio.json").exists()
    assert doc.get("ok") is True, (
        f"Studio first order contract failed.\nfailed_checks={doc.get('failed_checks')}\n"
        + "\n".join(f"  {'OK' if c['ok'] else 'FAIL'} {c['name']}: {c['detail']}"
                    for c in doc.get("checks", []))
    )
    assert doc.get("failed_checks") == []


def test_studio_first_order_report_schema_v1(tmp_path: Path) -> None:
    """Report has correct schema, order_id, and stage."""
    from tools.studio_first_order_contract_v1 import run_contract

    run_contract(workdir=tmp_path / "wd", report_path=tmp_path / "studio.json")

    raw = json.loads((tmp_path / "studio.json").read_text(encoding="utf-8"))
    assert raw.get("schema") == "studio_first_order_contract_v1"
    assert str(raw.get("order_id") or ""), "order_id not set in report"
    assert isinstance(raw.get("checks"), list) and len(raw["checks"]) >= 10


def test_studio_catalog_has_products_v1() -> None:
    """catalog_v1.json has at least one product with DEMO price."""
    assert _CATALOG.exists(), "catalog_v1.json not found"
    cat = json.loads(_CATALOG.read_text(encoding="utf-8"))
    products = cat.get("products")
    assert isinstance(products, list) and len(products) > 0, "catalog has no products"
    for p in products:
        assert "id" in p and "name" in p, f"product missing id/name: {p}"
        assert "price_demo" in p, f"product missing price_demo: {p.get('id')}"


def test_studio_products_page_has_catalog_ui_v1() -> None:
    """studio/ui/products.html has product catalog with price_demo and receipt link."""
    f = _STUDIO_UI / "products.html"
    assert f.exists(), "studio/ui/products.html not found"
    src = f.read_text(encoding="utf-8")
    assert "price_demo" in src, "products.html missing price_demo"
    assert "receipt" in src.lower(), "products.html missing receipt link"


def test_studio_product_page_has_order_form_v1() -> None:
    """studio/ui/product.html has order form with DEMO CTA."""
    f = _STUDIO_UI / "product.html"
    assert f.exists(), "studio/ui/product.html not found"
    src = f.read_text(encoding="utf-8")
    assert "DEMO" in src, "product.html missing DEMO CTA"
    assert "submit" in src.lower() or "btn" in src.lower(), "product.html missing submit/button"


def test_studio_receipt_has_download_and_verify_cta_v1() -> None:
    """studio/ui/receipt.html has Download DEMO, Download FULL, and verify command."""
    f = _STUDIO_UI / "receipt.html"
    assert f.exists(), "studio/ui/receipt.html not found"
    src = f.read_text(encoding="utf-8")
    assert "Download DEMO" in src, "receipt.html missing 'Download DEMO'"
    assert "Download FULL" in src, "receipt.html missing 'Download FULL'"
    assert "bundle_verify" in src, "receipt.html missing verify command"


def test_studio_receipt_has_demo_full_wording_v1() -> None:
    """studio/ui/receipt.html uses DEMO/FULL terminology (not just generic 'download')."""
    f = _STUDIO_UI / "receipt.html"
    src = f.read_text(encoding="utf-8")
    assert "DEMO_READY" in src or "DEMO" in src, "receipt.html missing DEMO stage wording"
    assert "FULL_READY" in src or "FULL" in src, "receipt.html missing FULL stage wording"


def test_studio_orders_page_exists_v1() -> None:
    """studio/ui/orders.html exists (my orders page)."""
    assert (_STUDIO_UI / "orders.html").exists(), "studio/ui/orders.html not found"


def test_studio_receipt_links_game_export_proof_v1() -> None:
    """studio/ui/receipt.html links to the game export proof (cross-organ trust)."""
    f = _STUDIO_UI / "receipt.html"
    src = f.read_text(encoding="utf-8")
    assert "gameExportProofCard" in src or "api/game/export" in src, \
        "receipt.html missing game export proof link"


def test_studio_order_create_and_advance_v1(tmp_path: Path) -> None:
    """create_order_mvp + advance returns a valid stage."""
    from studio.mvp_order_flow_v1 import create_order_mvp
    from studio.machine import advance

    workdir = tmp_path / "studio_wd"
    workdir.mkdir()

    res = create_order_mvp(
        repo_root=ROOT,
        workdir=workdir,
        template_id="python_cli",
        options={},
        order_id="629_test_order",
    )
    order_id = str(res.get("order_id") or "")
    assert order_id, "create_order_mvp returned no order_id"
    assert (workdir / "orders" / f"{order_id}.json").exists(), "order file not written"

    adv = advance(str(workdir), order_id, auto_payment=True)
    stage = str((adv or {}).get("stage") or "")
    assert stage in ("DEMO_READY", "FULL_READY", "PAYMENT_REQUIRED"), \
        f"unexpected stage after advance: {stage!r}"
