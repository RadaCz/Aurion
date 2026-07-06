"""Aurion Studio SaaS Matrix v1 (Patch 671).

Hard gate aggregating all Studio SaaS contracts (661-668).

Contracts:
  661 studio_saas_contract_v1 — full SaaS journey
  667 studio_payment_stub_contract_v1 — payment stub

Static checks:
  - admin.html exists
  - receipt.html has sha256
  - products.html has get-started copy
  - catalog_v1.json is valid JSON with products

Prints STUDIO_SAAS_MATRIX_PASS or STUDIO_SAAS_MATRIX_FAIL.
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

_STATIC_CHECKS = [
    ("admin_html_exists",       lambda: (ROOT / "studio" / "ui" / "admin.html").exists()),
    ("receipt_html_has_sha256", lambda: "sha256" in (ROOT / "studio" / "ui" / "receipt.html").read_text(encoding="utf-8").lower()),
    ("products_html_get_started", lambda: "studioGetStarted" in (ROOT / "studio" / "ui" / "products.html").read_text(encoding="utf-8")),
    ("catalog_json_valid",      lambda: bool(json.loads((ROOT / "studio" / "catalog_v1.json").read_text(encoding="utf-8")).get("products"))),
    ("payments_init_exists",    lambda: (ROOT / "studio" / "payments" / "__init__.py").exists()),
    ("mvp_order_flow_exists",   lambda: (ROOT / "studio" / "mvp_order_flow_v1.py").exists()),
]

_CONTRACTS = [
    ("661_studio_saas",         "tools.studio_saas_contract_v1",         "run_contract"),
    ("667_payment_stub",        "tools.studio_payment_stub_contract_v1", "run_contract"),
]


def run_matrix(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import importlib

    workdir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []

    # Static checks
    for slug, fn in _STATIC_CHECKS:
        try:
            ok = bool(fn())
            results.append({"slug": slug, "ok": ok, "failed_checks": [] if ok else ["static check failed"], "type": "static"})
            print(f"  [studio_saas_matrix] {slug}: {'OK' if ok else 'FAIL'}", flush=True)
        except (ImportError, OSError, KeyError, TypeError, ValueError,
                RuntimeError, AttributeError) as exc:
            results.append({"slug": slug, "ok": False, "failed_checks": [str(exc)], "type": "static"})
            print(f"  [studio_saas_matrix] {slug}: ERROR {exc}", flush=True)

    # Contract checks
    for slug, module_name, fn_name in _CONTRACTS:
        print(f"  [studio_saas_matrix] running {slug} ...", flush=True)
        contract_wd = workdir / slug
        contract_rp = workdir / f"{slug}_report.json"
        try:
            mod = importlib.import_module(module_name)
            fn = getattr(mod, fn_name)
            doc = fn(workdir=contract_wd, report_path=contract_rp)
            ok = bool(doc.get("ok"))
            failed = doc.get("failed_checks") or []
            results.append({"slug": slug, "ok": ok, "failed_checks": failed, "schema": doc.get("schema", ""), "type": "contract"})
            status = "PASS" if ok else f"FAIL({failed})"
            print(f"    {slug}: {status}", flush=True)
        except (ImportError, OSError, KeyError, TypeError, ValueError,
                RuntimeError, AttributeError, ConnectionError) as exc:
            results.append({"slug": slug, "ok": False, "failed_checks": [str(exc)], "schema": "", "type": "contract"})
            print(f"    {slug}: ERROR {exc}", flush=True)

    all_ok = all(r["ok"] for r in results)
    failed_slugs = [r["slug"] for r in results if not r["ok"]]

    doc: dict[str, Any] = {
        "schema": "studio_saas_matrix_v1",
        "ok": all_ok,
        "passed": sum(1 for r in results if r["ok"]),
        "total": len(results),
        "failed_slugs": failed_slugs,
        "results": results,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    banner = "STUDIO_SAAS_MATRIX_PASS" if all_ok else "STUDIO_SAAS_MATRIX_FAIL"
    print(f"\n{'='*52}", flush=True)
    print(f"  {banner}  ({doc['passed']}/{doc['total']} checks passed)", flush=True)
    if failed_slugs:
        print(f"  Failed: {failed_slugs}", flush=True)
    print(f"{'='*52}", flush=True)
    return doc


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "studio_saas_matrix_671"))
    p.add_argument("--report", default=str(ROOT / "reports" / "studio_saas_matrix_671.json"))
    a = p.parse_args()
    doc = run_matrix(
        workdir=guard_repo_write(Path(a.workdir).resolve()),
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    sys.exit(0 if doc["ok"] else 1)
