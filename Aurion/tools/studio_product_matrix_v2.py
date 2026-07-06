"""Aurion Studio Product Matrix v2 (Patch 742).

Readiness matrix for Studio as a product. Aggregates static surface checks plus
the productization contracts (733 validation, 737 QA, 739 payment) and the
end-to-end SaaS contract (661).

Areas: catalog, order_form, validation, demo, qa, receipt, payment, admin.

Prints STUDIO_PRODUCT_MATRIX_PASS or STUDIO_PRODUCT_MATRIX_FAIL.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_STATIC = [
    ("catalog_products_priced", lambda: _catalog_ok()),
    ("order_form_present", lambda: (ROOT / "studio" / "ui" / "products.html").exists()),
    ("receipt_page_present", lambda: (ROOT / "studio" / "ui" / "receipt.html").exists()),
    ("admin_page_present", lambda: (ROOT / "studio" / "ui" / "admin.html").exists()),
    ("orders_page_present", lambda: (ROOT / "studio" / "ui" / "orders.html").exists()),
    ("payments_package_present", lambda: (ROOT / "studio" / "payments" / "__init__.py").exists()),
]

_CONTRACTS = [
    ("validation_733", "tools.studio_requirements_validator_contract_v1", "workdir"),
    ("qa_737", "tools.studio_qa_contract_v1", "no_workdir"),
    ("payment_739", "tools.studio_payment_v2_contract_v1", "workdir"),
    ("saas_journey_661", "tools.studio_saas_contract_v1", "workdir"),
]


def _catalog_ok() -> bool:
    cat = json.loads((ROOT / "studio" / "catalog_v1.json").read_text(encoding="utf-8"))
    products = cat.get("products") or []
    return len(products) >= 1 and all("price_demo" in p and "price_full" in p for p in products)


def run_matrix(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import importlib

    workdir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []

    for slug, fn in _STATIC:
        try:
            ok = bool(fn())
            results.append({"slug": slug, "ok": ok, "type": "static"})
        except (OSError, ValueError, KeyError, TypeError) as e:
            results.append({"slug": slug, "ok": False, "type": "static", "detail": str(e)})

    for slug, module_name, mode in _CONTRACTS:
        print(f"  [studio_product_matrix] running {slug} ...", flush=True)
        try:
            mod = importlib.import_module(module_name)
            if mode == "workdir":
                doc = mod.run_contract(workdir=workdir / slug, report_path=workdir / f"{slug}.json")
            else:
                doc = mod.run_contract(report_path=workdir / f"{slug}.json")
            results.append({"slug": slug, "ok": bool(doc.get("ok")), "type": "contract",
                            "failed_checks": doc.get("failed_checks") or []})
        except (ImportError, OSError, KeyError, TypeError, ValueError,
                RuntimeError, AttributeError, ConnectionError) as e:
            results.append({"slug": slug, "ok": False, "type": "contract", "detail": str(e)})

    all_ok = all(r["ok"] for r in results)
    failed = [r["slug"] for r in results if not r["ok"]]

    doc: dict[str, Any] = {
        "schema": "studio_product_matrix_v2",
        "ok": all_ok,
        "verdict": "STUDIO_PRODUCT_MATRIX_PASS" if all_ok else "STUDIO_PRODUCT_MATRIX_FAIL",
        "passed": sum(1 for r in results if r["ok"]),
        "total": len(results),
        "failed_slugs": failed,
        "results": results,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    print(f"\n{'='*52}", flush=True)
    print(f"  {doc['verdict']}  ({doc['passed']}/{doc['total']})", flush=True)
    if failed:
        print(f"  Failed: {failed}", flush=True)
    print(f"{'='*52}", flush=True)
    return doc


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "studio_product_matrix_742"))
    p.add_argument("--report", default=str(ROOT / "reports" / "studio_product_matrix_742.json"))
    a = p.parse_args()
    doc = run_matrix(
        workdir=guard_repo_write(Path(a.workdir).resolve()),
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    sys.exit(0 if doc["ok"] else 1)
