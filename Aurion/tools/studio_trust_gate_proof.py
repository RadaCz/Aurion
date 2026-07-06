from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple

from aurion_core.canonical_json import canonical_dumps


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Export deterministic Studio trust gate proof report")
    p.add_argument("--work-root", required=True, help="Work root (writes reports/studio_trust_gate_proof.json)")
    return p.parse_args()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _candidate_deliverable_dirs(*, work_root: Path) -> Sequence[Path]:
    # Canonical preference: runtime deliverable inside work_root.
    # Keep the list explicit and ordered to avoid environment-dependent discovery.
    return (
        work_root / "studio" / "out" / "demo",
        work_root / "outputs_demo",
    )


def _pick_deliverable_dir(*, work_root: Path) -> Tuple[Optional[Path], str]:
    for d in _candidate_deliverable_dirs(work_root=work_root):
        if d.exists() and d.is_dir():
            return d, ""
    return None, "missing_deliverable_dir"


def verify_studio_trust_gate_v2(*, work_root: Path) -> Dict[str, Any]:
    """Verify the Studio deliverable trust gate from the runtime work_root.

    Contract (V2):
      - deliverable_dir must exist under work_root (runtime-only)
      - receipt.json must contain manifest_sha256
      - manifest.json sha256 must match receipt.manifest_sha256
    """

    deliverable_dir, dir_reason = _pick_deliverable_dir(work_root=work_root)

    receipt_path = (deliverable_dir / "receipt.json") if deliverable_dir else Path("__missing__")
    manifest_path = (deliverable_dir / "manifest.json") if deliverable_dir else Path("__missing__")

    receipt_present = bool(deliverable_dir is not None) and receipt_path.exists() and receipt_path.is_file()
    manifest_present = bool(deliverable_dir is not None) and manifest_path.exists() and manifest_path.is_file()

    receipt_manifest_sha256: str = ""
    manifest_sha256: str = ""
    product_contract_ok: bool = False
    product_contract_reason: Optional[str] = None

    ok = False
    reason: Optional[str] = None

    if deliverable_dir is None:
        reason = dir_reason
    elif not receipt_present:
        reason = "missing_receipt"
    elif not manifest_present:
        reason = "missing_manifest"
    else:
        try:
            manifest_sha256 = _sha256_bytes(manifest_path.read_bytes())
        except OSError:
            manifest_sha256 = ""

        try:
            obj = _read_json(receipt_path)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
            obj = None

        if not isinstance(obj, dict):
            reason = "invalid_receipt_json"
        else:
            v = obj.get("manifest_sha256")
            if not isinstance(v, str) or not v:
                reason = "missing_manifest_sha256"
            else:
                receipt_manifest_sha256 = str(v)
                hash_ok = bool(manifest_sha256) and receipt_manifest_sha256 == manifest_sha256
                ok = bool(hash_ok)
                reason = None if hash_ok else "manifest_hash_mismatch"

                # Product Contract V1 (additive): enforce only when the order carries product_id.
                # Legacy orders without product_id still PASS based on hash binding.
                order_id = obj.get("order_id") if isinstance(obj, dict) else None
                if isinstance(order_id, str) and order_id:
                    repo_root = Path(__file__).resolve().parents[1]
                    try:
                        manifest_obj = _read_json(manifest_path)
                    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
                        manifest_obj = None

                    if not isinstance(manifest_obj, dict):
                        ok = False
                        reason = reason or "invalid_manifest_json"
                    else:
                        # Load order record (primary current; legacy fallback).
                        order_path_a = work_root / "orders" / f"{order_id}.json"
                        order_path_b = work_root / "studio" / "orders" / f"{order_id}.json"
                        order_path = order_path_a if order_path_a.exists() else order_path_b
                        try:
                            order_obj = _read_json(order_path)
                        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
                            order_obj = None

                        if not isinstance(order_obj, dict):
                            ok = False
                            reason = reason or "missing_or_invalid_order"
                        else:
                            od = order_obj.get("order_data")
                            if not isinstance(od, dict):
                                ok = False
                                reason = reason or "invalid_order_data"
                            else:
                                expected_product_id = str(od.get("product_id") or "")
                                expected_template_id = ""
                                # Prefer explicit schema-driven template_id from order spec.
                                demo_spec = od.get("demo_spec")
                                if isinstance(demo_spec, dict):
                                    expected_template_id = str(demo_spec.get("template_id") or "")

                                if not expected_product_id:
                                    product_contract_ok = False
                                    product_contract_reason = "skipped_legacy_no_product_id"
                                else:
                                    # Catalog hash must bind to the repo's catalog file.
                                    catalog_path = repo_root / "studio" / "catalog_v1.json"
                                    try:
                                        catalog_bytes = catalog_path.read_bytes()
                                        expected_catalog_sha = _sha256_bytes(catalog_bytes)
                                        catalog_obj = json.loads(catalog_bytes.decode("utf-8"))
                                    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
                                        catalog_obj = None
                                        expected_catalog_sha = ""

                                    # Compute expected limits from the product block in the catalog.
                                    expected_limits: Dict[str, Any] = {}
                                    if isinstance(catalog_obj, dict):
                                        products = catalog_obj.get("products")
                                        if isinstance(products, list):
                                            for prod in products:
                                                if isinstance(prod, dict) and str(prod.get("id") or "") == expected_product_id:
                                                    expected_limits = {
                                                        "allowed_templates": list(prod.get("allowed_templates") or []),
                                                        "max_outputs": int(prod.get("max_outputs") or 0),
                                                        "required_entitlements": list(prod.get("required_entitlements") or []),
                                                    }
                                                    break

                                    # Compare bindings.
                                    m_product_id = str(manifest_obj.get("product_id") or "")
                                    m_template_id = str(manifest_obj.get("template_id") or "")
                                    m_catalog_sha = str(manifest_obj.get("catalog_sha256") or "")
                                    m_limits = manifest_obj.get("limits")

                                    if m_product_id != expected_product_id:
                                        ok = False
                                        reason = "product_id_mismatch"
                                    elif expected_template_id and m_template_id != expected_template_id:
                                        ok = False
                                        reason = "template_id_mismatch"
                                    elif expected_catalog_sha and m_catalog_sha != expected_catalog_sha:
                                        ok = False
                                        reason = "catalog_sha_mismatch"
                                    elif not isinstance(m_limits, dict) or m_limits != expected_limits:
                                        ok = False
                                        reason = "limits_mismatch"
                                    else:
                                        product_contract_ok = True
                                        product_contract_reason = None

    deliverable_dir_rel = ""
    if deliverable_dir is not None:
        try:
            deliverable_dir_rel = str(deliverable_dir.relative_to(work_root)).replace("\\", "/")
        except ValueError:
            deliverable_dir_rel = str(deliverable_dir).replace("\\", "/")

    return {
        "schema": "studio_trust_gate_proof_v2",
        "ok": bool(ok),
        "reason": reason,
        "product_contract_ok": bool(product_contract_ok),
        "product_contract_reason": product_contract_reason,
        "deliverable_dir": str(deliverable_dir_rel),
        "receipt_present": bool(receipt_present),
        "manifest_present": bool(manifest_present),
        "receipt_manifest_sha256": str(receipt_manifest_sha256),
        "manifest_sha256": str(manifest_sha256),
    }


def export_studio_trust_gate_proof(*, repo_root: Path, work_root: Path) -> Path:
    """Write reports/studio_trust_gate_proof.json deterministically.

    Starter trust gate (v219):
      - receipt.json must contain manifest_sha256
      - deliverable manifest.json sha256 must match receipt.manifest_sha256

    This is intentionally scoped to ONE product output (demo) to keep the patch minimal.
    """

    # v220: runtime-only deliverable verification. repo_root remains for backward compatibility.
    report: Dict[str, Any] = verify_studio_trust_gate_v2(work_root=work_root)

    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out = reports_dir / "studio_trust_gate_proof.json"
    out.write_text(canonical_dumps(report), encoding="utf-8")
    return out


def main() -> int:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(args.work_root).resolve()
    export_studio_trust_gate_proof(repo_root=repo_root, work_root=work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
