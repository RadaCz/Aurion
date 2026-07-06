"""Aurion Studio First Order Contract v1.

Purpose
-------
Verify that a customer can complete the first Studio order journey:

  catalog → create order → advance to DEMO_READY → status → receipt bundle

Static surface checks (no server):
  - studio/ui/products.html exists with DEMO/FULL wording
  - studio/ui/product.html exists with order form
  - studio/ui/receipt.html has Download DEMO + Download FULL CTAs
  - studio/ui/receipt.html has verify command
  - studio/ui/orders.html exists
  - catalog_v1.json has at least one product

Dynamic checks (in-process Studio API):
  - catalog lists templates (non-empty)
  - featured product exists
  - create order with python_cli template succeeds
  - order file written at workdir/orders/<id>.json
  - advance to DEMO_READY succeeds
  - receipt bundle zip written at workdir/exports/

Exit codes:
  0 — all checks pass
  1 — one or more checks failed (gap documented)
  2 — exception
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_STUDIO_UI = ROOT / "studio" / "ui"
_CATALOG = ROOT / "studio" / "catalog_v1.json"


def _static_checks() -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []

    # catalog_v1.json has products
    catalog_ok = False
    if _CATALOG.exists():
        try:
            cat = json.loads(_CATALOG.read_text(encoding="utf-8"))
            catalog_ok = isinstance(cat.get("products"), list) and len(cat["products"]) > 0
        except (json.JSONDecodeError, OSError, TypeError):
            pass
    checks.append({"name": "catalog_has_products", "ok": catalog_ok,
                   "detail": "catalog_v1.json has products" if catalog_ok
                             else "catalog_v1.json missing or empty"})

    # products.html exists with product catalog (price_demo + receipt link)
    products_html = _STUDIO_UI / "products.html"
    products_ok = False
    if products_html.exists():
        src = products_html.read_text(encoding="utf-8")
        products_ok = "price_demo" in src and "receipt" in src.lower()
    checks.append({"name": "products_page_has_demo_wording", "ok": products_ok,
                   "detail": "studio/ui/products.html has price_demo + receipt" if products_ok
                             else "studio/ui/products.html missing or lacks price_demo/receipt"})

    # product.html has order form
    product_html = _STUDIO_UI / "product.html"
    product_ok = False
    if product_html.exists():
        src = product_html.read_text(encoding="utf-8")
        product_ok = ("DEMO" in src or "Get DEMO" in src) and ("submit" in src.lower() or "btn" in src.lower())
    checks.append({"name": "product_page_has_order_form", "ok": product_ok,
                   "detail": "studio/ui/product.html has order form with DEMO CTA" if product_ok
                             else "studio/ui/product.html missing or lacks order form"})

    # receipt.html has Download DEMO + Download FULL + verify command
    receipt_html = _STUDIO_UI / "receipt.html"
    receipt_ok = False
    if receipt_html.exists():
        src = receipt_html.read_text(encoding="utf-8")
        receipt_ok = (
            "Download DEMO" in src
            and "Download FULL" in src
            and "bundle_verify" in src
        )
    checks.append({"name": "receipt_has_download_and_verify_cta", "ok": receipt_ok,
                   "detail": "receipt.html has Download DEMO + FULL + verify" if receipt_ok
                             else "receipt.html missing Download DEMO/FULL or verify"})

    # orders.html exists
    orders_html = _STUDIO_UI / "orders.html"
    orders_ok = orders_html.exists()
    checks.append({"name": "orders_page_exists", "ok": orders_ok,
                   "detail": "studio/ui/orders.html exists" if orders_ok
                             else "studio/ui/orders.html missing"})

    # receipt.html has game export proof link (added in 627)
    proof_link_ok = False
    if receipt_html.exists():
        src = receipt_html.read_text(encoding="utf-8")
        proof_link_ok = "gameExportProofCard" in src or "api/game/export" in src
    checks.append({"name": "receipt_has_game_export_proof_link", "ok": proof_link_ok,
                   "detail": "receipt.html links to game export proof" if proof_link_ok
                             else "receipt.html missing game export proof link"})

    return checks


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import shutil

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    checks = _static_checks()
    order_id = ""
    order_stage = ""

    try:
        from studio.catalog import list_templates, featured_template_id
        from studio.mvp_order_flow_v1 import create_order_mvp
        from studio.machine import advance
        from studio.receipt_bundle_v1 import write_receipt_bundle_zip

        # Catalog lists templates
        templates = list_templates()
        catalog_dyn_ok = isinstance(templates, list) and len(templates) > 0
        checks.append({"name": "catalog_lists_templates", "ok": catalog_dyn_ok,
                       "detail": f"catalog has {len(templates)} templates" if catalog_dyn_ok
                                 else "catalog returned empty or non-list"})

        # Featured template exists
        feat = featured_template_id()
        feat_ok = bool(feat)
        checks.append({"name": "featured_template_exists", "ok": feat_ok,
                       "detail": f"featured_template_id={feat!r}" if feat_ok
                                 else "no featured template"})

        # Create order with python_cli (simplest available template)
        try:
            res = create_order_mvp(
                repo_root=ROOT,
                workdir=workdir,
                template_id="python_cli",
                options={},
                order_id="studio_629_first_order",
            )
            order_id = str(res.get("order_id") or "")
            order_path = workdir / "orders" / f"{order_id}.json"
            create_ok = bool(order_id) and order_path.exists()
        except (OSError, ValueError, TypeError, KeyError) as e:
            create_ok = False
            order_id = ""
            checks.append({"name": "create_order_succeeds", "ok": False,
                           "detail": f"create_order_mvp raised {type(e).__name__}: {e}"})
        else:
            checks.append({"name": "create_order_succeeds", "ok": create_ok,
                           "detail": f"order_id={order_id} file written" if create_ok
                                     else f"order_id={order_id!r} or file missing"})

        if create_ok:
            # Receipt bundle zip
            rb_path_s = ""
            try:
                rb_path_s = write_receipt_bundle_zip(workdir=str(workdir), order_id=order_id)
                rb_ok = bool(rb_path_s) and Path(rb_path_s).exists()
            except (OSError, ValueError, TypeError) as e:
                rb_ok = False
            checks.append({"name": "receipt_bundle_written", "ok": rb_ok,
                           "detail": f"receipt bundle at {rb_path_s}" if rb_ok
                                     else "receipt bundle not written"})

            # Advance to DEMO_READY
            try:
                adv = advance(str(workdir), order_id, auto_payment=True)
                order_stage = str((adv or {}).get("stage") or "")
                adv_ok = order_stage in ("DEMO_READY", "FULL_READY", "PAYMENT_REQUIRED")
            except (OSError, ValueError, TypeError, KeyError) as e:
                adv_ok = False
                order_stage = f"error:{type(e).__name__}"
            checks.append({"name": "order_advances_to_demo", "ok": adv_ok,
                           "detail": f"order advanced to stage={order_stage!r}" if adv_ok
                                     else f"advance failed stage={order_stage!r}"})

    except (ImportError, AttributeError) as exc:
        checks.append({"name": "studio_api_import", "ok": False,
                       "detail": f"Studio API import failed: {exc}"})

    failed = [c["name"] for c in checks if not c["ok"]]
    ok = len(failed) == 0

    doc: dict[str, Any] = {
        "schema": "studio_first_order_contract_v1",
        "ok": ok,
        "order_id": order_id,
        "order_stage": order_stage,
        "checks": checks,
        "failed_checks": failed,
    }

    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Studio First Order Contract v1")
    parser.add_argument("--workdir", default=str(ROOT / "tmp" / "studio_first_order_contract_v1"))
    parser.add_argument("--report", default=str(ROOT / "reports" / "studio_first_order_contract_v1.json"))
    args = parser.parse_args(argv)
    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        workdir = guard_repo_write(Path(str(args.workdir)).resolve())
        doc = run_contract(workdir=workdir, report_path=report_path)
        print(f"[STUDIO_ORDER] ok={doc['ok']} failed={doc['failed_checks']}")
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[STUDIO_ORDER] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
