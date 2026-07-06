from __future__ import annotations

"""tools.studio_full_order_seed

Studio FULL order seed (deterministic, idempotent)
--------------------------------------------------
Purpose
  Provide a single, deterministic "seed" routine that makes the Studio lane
  reproducible in a clean work_root without manual steps.

  The seed routine creates/ensures:
    order → paid marker → FULL_READY bundle → trust gate → hash-verified download

  It is intentionally local/offline:
    - no network
    - no time
    - no random/uuid

This tool is a shared building block for:
  - tools/studio_commerce_proof.py
  - tools/studio_full_order_e2e_proof.py

Writes (work_root):
  - orders/<order_id>.json
  - payments/<order_id>.json
  - exports/<...>.zip (FULL_READY bundle)
  - studio/out/demo/manifest.json
  - studio/out/demo/receipt.json
  - studio ledger / run artifacts created by studio.e2e
"""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Ensure deterministic Studio FULL order seed in work_root")
    p.add_argument("--work-root", required=True, help="Work root")
    p.add_argument("--seed", type=int, default=1, help="Deterministic seed (reserved for future use)")
    return p.parse_args()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(65536)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def ensure_studio_full_order_seed(
    *,
    repo_root: Path,
    work_root: Path,
    seed: int,
    order_key: str,
) -> Tuple[str, Path, str]:
    """Ensure a deterministic FULL order exists.

    Returns:
      (order_id, zip_path, zip_sha256)
    """

    # Import locally to keep tool import surface minimal/deterministic.
    from studio.catalog_v1 import load_product_catalog_v1
    from studio.deliverables import list_deliverables
    from studio.http_api import _set_entitlement_paid
    from studio.intake import confirm_payment, create_order_from_template, deterministic_order_id
    from studio.order_lifecycle import mark_stage
    from studio.e2e import run_e2e
    from tools.studio_trust_gate_proof import verify_studio_trust_gate_v2

    product_id = "starter_pack_v1"
    options: Dict[str, Any] = {}

    # Resolve a stable template_id from the product catalog.
    template_id: Optional[str] = None
    try:
        cat = load_product_catalog_v1()
        prod = next(
            (p for p in (cat.get("products") or []) if isinstance(p, dict) and p.get("id") == product_id),
            None,
        )
        allowed = list((prod or {}).get("allowed_templates") or [])
        template_id = str(allowed[0]) if len(allowed) > 0 else None
    except (OSError, ValueError, TypeError):
        template_id = None

    if template_id is None or str(template_id).strip() == "":
        raise RuntimeError("missing_template_for_product")

    order_id = deterministic_order_id(str(order_key), template_id, options)

    # Idempotent create.
    create_order_from_template(
        work_root,
        order_id,
        template_id,
        options=options,
        overwrite=False,
        product_id=product_id,
    )
    mark_stage(workdir=work_root, order_id=order_id, stage="CREATED")

    payment_path = work_root / "payments" / f"{order_id}.json"
    if not payment_path.is_file():
        confirm_payment(work_root, order_id=order_id, provider="local_marker", amount="0", currency="USD", overwrite=False)
    _set_entitlement_paid(workdir=work_root, order_id=order_id, paid=True)
    mark_stage(workdir=work_root, order_id=order_id, stage="PAID")

    # Prefer existing FULL_READY deliverable.
    deliverables = list_deliverables(str(work_root))
    rec = None
    for d in deliverables:
        if not isinstance(d, dict):
            continue
        if d.get("kind") != "bundle":
            continue
        if d.get("order_id") != str(order_id):
            continue
        if d.get("stage") != "FULL_READY":
            continue
        rec = d

    if rec is None:
        e2e = run_e2e(str(work_root), order_id=str(order_id), run_dir=None, auto_payment=False)
        bundle_zip = e2e.get("bundle_zip")
        bundle_sha256 = e2e.get("bundle_sha256")
        if not isinstance(bundle_zip, str) or not bundle_zip:
            raise RuntimeError("missing_bundle_zip")
        if not isinstance(bundle_sha256, str) or len(bundle_sha256) != 64:
            raise RuntimeError("missing_bundle_sha256")
        zip_path = Path(bundle_zip)
        expected_zip_sha256 = str(bundle_sha256)
    else:
        zip_rel = rec.get("zip")
        expected_zip_sha256 = str(rec.get("sha256") or "")
        if not isinstance(zip_rel, str) or not zip_rel:
            raise RuntimeError("missing_manifest_zip_relpath")
        if len(expected_zip_sha256) != 64:
            raise RuntimeError("missing_manifest_zip_sha256")
        zip_path = work_root / Path(zip_rel)
        if not zip_path.is_file():
            raise RuntimeError("missing_manifest_zip_file")

    mark_stage(workdir=work_root, order_id=order_id, stage="BUILT")

    # Ensure runtime trust files exist, but NEVER rewrite existing trust surface.
    try:
        from studio.deliverable_trust_files import ensure_demo_deliverable_trust_files

        demo_dir = work_root / "studio" / "out" / "demo"
        manifest_path = demo_dir / "manifest.json"
        receipt_path = demo_dir / "receipt.json"

        if not manifest_path.is_file():
            ensure_demo_deliverable_trust_files(
                workdir=work_root,
                order_id=str(order_id),
                stage="FULL_READY",
                key_files=None,
            )
        elif not receipt_path.is_file():
            m_obj = json.loads(manifest_path.read_text(encoding="utf-8"))
            m_bytes = canonical_dumps(m_obj).encode("utf-8")
            m_sha = hashlib.sha256(m_bytes).hexdigest()
            demo_dir.mkdir(parents=True, exist_ok=True)
            receipt_path.write_text(
                canonical_dumps(
                    {
                        "schema": "studio_receipt_v1",
                        "order_id": str(order_id),
                        "stage": "FULL_READY",
                        "manifest_sha256": str(m_sha),
                    }
                ),
                encoding="utf-8",
            )
    except (OSError, ValueError, TypeError, ImportError, json.JSONDecodeError):
        pass

    v = verify_studio_trust_gate_v2(work_root=work_root)
    if not bool(v.get("ok")):
        raise RuntimeError(f"trust_gate_failed:{v.get('reason')}")
    mark_stage(workdir=work_root, order_id=order_id, stage="VERIFIED")

    downloaded_zip_sha256 = _sha256_file(zip_path)
    if downloaded_zip_sha256 != expected_zip_sha256:
        raise RuntimeError("downloaded_zip_sha256_mismatch")
    mark_stage(workdir=work_root, order_id=order_id, stage="DOWNLOADED")

    return (str(order_id), zip_path, str(downloaded_zip_sha256))


def main() -> int:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(args.work_root).resolve()
    ensure_studio_full_order_seed(repo_root=repo_root, work_root=work_root, seed=int(args.seed), order_key="studio_commerce_proof")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
