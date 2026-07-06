from __future__ import annotations

import hashlib
import json
from pathlib import Path
import os
from typing import Any, List, Dict, Optional

from aurion_core.canonical_json import canonical_dumps


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def ensure_demo_deliverable_trust_files(
    *,
    workdir: str,
    order_id: str,
    stage: str,
    key_files: Optional[List[str]] = None,
) -> Dict[str, str]:
    """Ensure studio/out/demo/{manifest.json,receipt.json} exists and is self-consistent.

    This is a minimal runtime-only trust surface used by the Studio trust gate.
    It is deterministic and does not depend on time/random/uuid.

    Returns: {deliverable_dir, manifest_sha256}.
    """

    oid = str(order_id)
    st = str(stage or "")
    files = list(key_files or [])
    files = [str(x) for x in files if isinstance(x, str) and str(x)]
    files = sorted(set(files))

    items: List[Dict[str, str]] = []
    for rel in files:
        p = os.path.join(workdir, rel)
        if os.path.isfile(p):
            items.append({"path": rel.replace("\\", "/"), "sha256": _sha256_file(p)})
        else:
            items.append({"path": rel.replace("\\", "/"), "sha256": ""})

    # Product Contract V1 (additive): bind deliverable to order+catalog snapshot.
    product_id = ""
    template_id = ""
    limits: Dict[str, Any] = {
        "allowed_templates": [],
        "max_outputs": 0,
        "required_entitlements": [],
    }
    catalog_sha256 = ""

    try:
        # Order location contract:
        #   primary: work_root/orders/<order_id>.json
        #   legacy fallback: work_root/studio/orders/<order_id>.json
        order_path = Path(workdir) / "orders" / f"{oid}.json"
        if not order_path.exists():
            order_path = Path(workdir) / "studio" / "orders" / f"{oid}.json"
        order_obj = json.loads(order_path.read_text(encoding="utf-8"))
        if isinstance(order_obj, dict):
            od = order_obj.get("order_data")
            if isinstance(od, dict):
                pid = od.get("product_id")
                if isinstance(pid, str):
                    product_id = pid

                spec_key = "demo_spec" if st.upper().startswith("DEMO") else "full_spec"
                spec = od.get(spec_key)
                if isinstance(spec, dict):
                    tid = spec.get("template_id")
                    if isinstance(tid, str):
                        template_id = tid

                snap = od.get("catalog_snapshot")
                if isinstance(snap, dict):
                    at = snap.get("allowed_templates")
                    me = snap.get("max_outputs")
                    re = snap.get("required_entitlements")
                    if isinstance(at, list) and all(isinstance(x, str) for x in at):
                        limits["allowed_templates"] = list(at)
                    if isinstance(me, int) and me >= 0:
                        limits["max_outputs"] = int(me)
                    if isinstance(re, list) and all(isinstance(x, str) for x in re):
                        limits["required_entitlements"] = list(re)

        repo_root = Path(__file__).resolve().parents[1]
        catalog_path = repo_root / "studio" / "catalog_v1.json"
        catalog_sha256 = hashlib.sha256(catalog_path.read_bytes()).hexdigest()
    except (OSError, ValueError, json.JSONDecodeError):
        # Legacy/partial orders can still be verified via hash binding.
        pass

    manifest_obj = {
        "schema": "studio_manifest_v1",
        "order_id": oid,
        "stage": st,
        "product_id": product_id,
        "template_id": template_id,
        "limits": limits,
        "catalog_sha256": catalog_sha256,
        "files": items,
    }
    manifest_bytes = canonical_dumps(manifest_obj).encode("utf-8")
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()

    out_dir = os.path.join(workdir, "studio", "out", "demo")
    os.makedirs(out_dir, exist_ok=True)
    manifest_path = os.path.join(out_dir, "manifest.json")
    receipt_path = os.path.join(out_dir, "receipt.json")

    # Write canonical bytes.
    with open(manifest_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(canonical_dumps(manifest_obj))

    receipt_obj = {
        "schema": "studio_receipt_v1",
        "order_id": oid,
        "stage": st,
        "manifest_sha256": manifest_sha,
    }
    with open(receipt_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(canonical_dumps(receipt_obj))

    return {"deliverable_dir": out_dir.replace("\\", "/"), "manifest_sha256": manifest_sha}
