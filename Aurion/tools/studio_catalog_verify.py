"""Studio Product Catalog verification tool.

Run from repo root:
  python -m tools.studio_catalog_verify --work-root <work_root>

Produces:
  <work_root>/reports/studio_catalog_verify.json
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aurion_core.canonical_json import canonical_dumps


CATALOG_REL_PATH = Path("studio") / "catalog_v1.json"
REPORT_REL_PATH = Path("reports") / "studio_catalog_verify.json"


@dataclass(frozen=True)
class CatalogVerifyResult:
    ok: bool
    errors: list[str]
    product_count: int


def _repo_root_from_here() -> Path:
    # tools/.. => repo root
    return Path(__file__).resolve().parents[1]


def _load_catalog_json(repo_root: Path) -> dict[str, Any]:
    p = repo_root / CATALOG_REL_PATH
    if not p.exists():
        raise FileNotFoundError(f"Missing catalog file: {p}")
    raw = p.read_text(encoding="utf-8")
    import json

    return json.loads(raw)


def _validate_catalog(data: dict[str, Any]) -> CatalogVerifyResult:
    errors: list[str] = []

    schema = data.get("schema")
    version = data.get("version")
    products = data.get("products")

    if schema != "studio_catalog_v1":
        errors.append("schema must be 'studio_catalog_v1'")
    if version != 1:
        errors.append("version must be 1")
    if not isinstance(products, list):
        errors.append("products must be a list")
        return CatalogVerifyResult(ok=False, errors=errors, product_count=0)

    seen_ids: set[str] = set()

    required_keys = {
        "id",
        "name",
        "description",
        "price_demo",
        "price_full",
        "allowed_templates",
        "max_outputs",
        "required_entitlements",
    }

    optional_keys = {
        # Human-facing note used by Studio UI; not part of the core contract.
        "sla_note",
        # Marketing metadata: UI badge label and featured flag.
        "badge",
        "featured",
    }

    for idx, prod in enumerate(products):
        if not isinstance(prod, dict):
            errors.append(f"products[{idx}] must be an object")
            continue

        missing = required_keys - set(prod.keys())
        extra = set(prod.keys()) - required_keys - optional_keys
        if missing:
            errors.append(f"products[{idx}] missing keys: {sorted(missing)}")
        if extra:
            errors.append(f"products[{idx}] has unknown keys: {sorted(extra)}")

        pid = prod.get("id")
        if not isinstance(pid, str) or not pid.strip():
            errors.append(f"products[{idx}].id must be non-empty string")
        else:
            if pid in seen_ids:
                errors.append(f"duplicate product id: {pid}")
            seen_ids.add(pid)

        for k in ("name", "description"):
            v = prod.get(k)
            if not isinstance(v, str) or not v.strip():
                errors.append(f"products[{idx}].{k} must be non-empty string")

        if "sla_note" in prod:
            v = prod.get("sla_note")
            if not isinstance(v, str) or not v.strip():
                errors.append(f"products[{idx}].sla_note must be non-empty string")

        for k in ("price_demo", "price_full"):
            v = prod.get(k)
            if not isinstance(v, int) or v < 0:
                errors.append(f"products[{idx}].{k} must be int >= 0")

        at = prod.get("allowed_templates")
        if not isinstance(at, list) or not at:
            errors.append(f"products[{idx}].allowed_templates must be non-empty list")
        else:
            for j, t in enumerate(at):
                if not isinstance(t, str) or not t.strip():
                    errors.append(f"products[{idx}].allowed_templates[{j}] must be non-empty string")

        mo = prod.get("max_outputs")
        if not isinstance(mo, int) or mo <= 0:
            errors.append(f"products[{idx}].max_outputs must be int > 0")

        ent = prod.get("required_entitlements")
        if not isinstance(ent, list):
            errors.append(f"products[{idx}].required_entitlements must be a list")
        else:
            for j, e in enumerate(ent):
                if not isinstance(e, str) or not e.strip():
                    errors.append(f"products[{idx}].required_entitlements[{j}] must be non-empty string")

    return CatalogVerifyResult(ok=(len(errors) == 0), errors=errors, product_count=len(products))


def export_studio_catalog_verify_report(work_root: Path) -> Path:
    repo_root = _repo_root_from_here()
    data = _load_catalog_json(repo_root)
    res = _validate_catalog(data)

    products = data.get("products")
    if not isinstance(products, list):
        products = []

    report = {
        "schema": "studio_catalog_verify_v1",
        "ok": res.ok,
        "product_count": res.product_count,
        "products": products,
        "errors": res.errors,
    }

    out_path = work_root / REPORT_REL_PATH
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(canonical_dumps(report) + "\n", encoding="utf-8")
    return out_path


# Stable public alias used by tools.scoreboard_verify and tests.
# tools.scoreboard_verify calls this with keyword args repo_root/work_root (strings).
def export_studio_catalog_verify(*, repo_root: str, work_root: str) -> Path:
    _ = repo_root  # kept for signature stability; catalog path is relative to repo root.
    return export_studio_catalog_verify_report(Path(work_root))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work-root", default="_aurion_work_root")
    args = ap.parse_args(argv)

    work_root = Path(args.work_root)
    try:
        export_studio_catalog_verify_report(work_root)
    except (OSError, ValueError, json.JSONDecodeError) as e:
        # Ops discipline: do not catch Exception base type in tools.
        # Still emit a deterministic failure report for the expected error classes.
        out_path = work_root / REPORT_REL_PATH
        out_path.parent.mkdir(parents=True, exist_ok=True)
        report = {
            "schema": "studio_catalog_verify_v1",
            "ok": False,
            "product_count": 0,
            "errors": [f"exception: {type(e).__name__}: {e}"],
        }
        out_path.write_text(canonical_dumps(report) + "\n", encoding="utf-8")
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
