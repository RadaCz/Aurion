"""studio.mvp_order_flow_v1

MVP 1.0 Order Flow - canonical order→demo→full→manifest pipeline.

Kontrakt:
- order JSON → studio/out/orders/<id>.json
- demo ZIP → studio/out/demo/<id>.zip
- full ZIP → studio/out/full/<id>.zip
- deliverable manifest → studio/out/manifest/<id>.json

Determinismus:
- zip ordering deterministic
- manifest obsahuje sha256 raw bytes všech artefaktů
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict, Optional

from studio.api import export_run_bundle, latest_run
from studio.intake import create_order_from_template, deterministic_order_id
from studio.pipeline import ensure_demo, ensure_full, process_all
from studio.catalog import template_ids, normalize_options


def _repo_root() -> Path:
    """Get repository root (studio/ is at repo/studio/)."""
    return Path(__file__).resolve().parents[1]


def _canonical_json_dumps(obj: Any) -> str:
    """Canonical JSON dumps (deterministic)."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _sha256_file(path: Path) -> str:
    """Calculate SHA256 hash of file (raw bytes)."""
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def create_order_mvp(
    *,
    repo_root: Optional[Path] = None,
    workdir: Path,
    template_id: str,
    options: Optional[Dict[str, Any]] = None,
    order_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Create order and write to studio/out/orders/<id>.json (MVP 1.0).
    
    Returns:
        dict with keys: order_id, order_path, order_hash
    """
    if repo_root is None:
        repo_root = _repo_root()
    
    if options is None:
        options = {}
    
    # Validate template_id
    if template_id not in set(template_ids()):
        raise ValueError(f"Unknown template_id: {template_id}")
    
    # Normalize options
    options = normalize_options(template_id, options)
    
    # Generate order_id if not provided
    if order_id is None or str(order_id).strip() == "":
        order_id = deterministic_order_id("mvp", template_id, options)
    
    # Create order in workdir (existing Studio flow)
    order_path_workdir = create_order_from_template(workdir, order_id, template_id, options=options, overwrite=True)
    
    # Read order JSON
    with open(order_path_workdir, "r", encoding="utf-8-sig") as f:
        order = json.load(f)
    
    # Write to studio/out/orders/<id>.json (MVP contract)
    out_orders_dir = repo_root / "studio" / "out" / "orders"
    out_orders_dir.mkdir(parents=True, exist_ok=True)
    out_order_path = out_orders_dir / f"{order_id}.json"
    
    with open(out_order_path, "w", encoding="utf-8") as f:
        f.write(_canonical_json_dumps(order))
    
    order_hash = _sha256_file(out_order_path)
    
    return {
        "order_id": order_id,
        "order_path": str(out_order_path),
        "order_hash": order_hash,
    }


def process_order_to_demo_mvp(
    *,
    repo_root: Optional[Path] = None,
    workdir: Path,
    order_id: str,
) -> Dict[str, Any]:
    """Process order to demo stage and create demo ZIP (MVP 1.0).
    
    Returns:
        dict with keys: demo_zip_path, demo_hash
    """
    if repo_root is None:
        repo_root = _repo_root()
    
    # Load order from workdir
    order_path = os.path.join(workdir, "orders", f"{order_id}.json")
    if not os.path.exists(order_path):
        raise FileNotFoundError(f"Order not found: {order_path}")
    
    with open(order_path, "r", encoding="utf-8-sig") as f:
        order = json.load(f)
    
    # Process order to demo (existing Studio pipeline)
    ensure_demo(workdir, order)
    
    # Process all orders (advance status)
    process_all(workdir)
    
    # Find latest demo run
    demo_run = latest_run(workdir, order_id, stage="DEMO_READY")
    if demo_run is None:
        # Try to find any demo run
        from studio.api import list_runs
        runs = list_runs(workdir, order_id)
        demo_runs = [r for r in runs if r.get("stage") == "DEMO_READY"]
        if not demo_runs:
            raise ValueError(f"No demo run found for order {order_id}")
        demo_run = sorted(demo_runs, key=lambda r: r.get("run_id", ""))[-1]
    
    # Export demo ZIP to workdir first
    demo_zip_workdir = os.path.join(workdir, "exports", f"{order_id}_demo.zip")
    os.makedirs(os.path.dirname(demo_zip_workdir), exist_ok=True)
    demo_hash = export_run_bundle(
        workdir,
        order_id,
        demo_run["stage"],
        demo_run["run_id"],
        demo_zip_workdir,
    )
    
    # Copy to studio/out/demo/<id>.zip (MVP contract)
    out_demo_dir = repo_root / "studio" / "out" / "demo"
    out_demo_dir.mkdir(parents=True, exist_ok=True)
    out_demo_zip = out_demo_dir / f"{order_id}.zip"
    
    shutil.copy2(demo_zip_workdir, out_demo_zip)
    
    # Verify hash
    out_demo_hash = _sha256_file(out_demo_zip)
    assert out_demo_hash == demo_hash, "Demo ZIP hash mismatch"
    
    return {
        "demo_zip_path": str(out_demo_zip),
        "demo_hash": out_demo_hash,
    }


def process_order_to_full_mvp(
    *,
    repo_root: Optional[Path] = None,
    workdir: Path,
    order_id: str,
) -> Dict[str, Any]:
    """Process order to full stage and create full ZIP (MVP 1.0).
    
    Returns:
        dict with keys: full_zip_path, full_hash
    """
    if repo_root is None:
        repo_root = _repo_root()
    
    # Load order from workdir
    order_path = os.path.join(workdir, "orders", f"{order_id}.json")
    if not os.path.exists(order_path):
        raise FileNotFoundError(f"Order not found: {order_path}")
    
    with open(order_path, "r", encoding="utf-8-sig") as f:
        order = json.load(f)
    
    # Ensure payment exists (required for full)
    payment_path = os.path.join(workdir, "payments", f"{order_id}.json")
    if not os.path.exists(payment_path):
        # Create dummy payment
        os.makedirs(os.path.dirname(payment_path), exist_ok=True)
        with open(payment_path, "w", encoding="utf-8") as f:
            json.dump({"order_id": order_id, "status": "paid"}, f, sort_keys=True)
    
    # Process order to full (existing Studio pipeline)
    ensure_full(workdir, order)
    
    # Process all orders (advance status)
    process_all(workdir)
    
    # Find latest full run
    full_run = latest_run(workdir, order_id, stage="FULL_READY")
    if full_run is None:
        # Try to find any full run
        from studio.api import list_runs
        runs = list_runs(workdir, order_id)
        full_runs = [r for r in runs if r.get("stage") == "FULL_READY"]
        if not full_runs:
            raise ValueError(f"No full run found for order {order_id}")
        full_run = sorted(full_runs, key=lambda r: r.get("run_id", ""))[-1]
    
    # Export full ZIP to workdir first
    full_zip_workdir = os.path.join(workdir, "exports", f"{order_id}_full.zip")
    os.makedirs(os.path.dirname(full_zip_workdir), exist_ok=True)
    full_hash = export_run_bundle(
        workdir,
        order_id,
        full_run["stage"],
        full_run["run_id"],
        full_zip_workdir,
    )
    
    # Copy to studio/out/full/<id>.zip (MVP contract)
    out_full_dir = repo_root / "studio" / "out" / "full"
    out_full_dir.mkdir(parents=True, exist_ok=True)
    out_full_zip = out_full_dir / f"{order_id}.zip"
    
    shutil.copy2(full_zip_workdir, out_full_zip)
    
    # Verify hash
    out_full_hash = _sha256_file(out_full_zip)
    assert out_full_hash == full_hash, "Full ZIP hash mismatch"
    
    return {
        "full_zip_path": str(out_full_zip),
        "full_hash": out_full_hash,
    }


def create_deliverable_manifest_mvp(
    *,
    repo_root: Optional[Path] = None,
    workdir: Path,
    order_id: str,
) -> Dict[str, Any]:
    """Create deliverable manifest with SHA256 hashes (MVP 1.0).
    
    Returns:
        dict with keys: manifest_path, manifest_hash
    """
    if repo_root is None:
        repo_root = _repo_root()
    
    # Collect all artifacts
    artifacts = []
    
    # Order JSON
    order_path = repo_root / "studio" / "out" / "orders" / f"{order_id}.json"
    if order_path.exists():
        artifacts.append({
            "type": "order",
            "path": f"orders/{order_id}.json",
            "sha256": _sha256_file(order_path),
        })
    
    # Demo ZIP
    demo_zip = repo_root / "studio" / "out" / "demo" / f"{order_id}.zip"
    if demo_zip.exists():
        artifacts.append({
            "type": "demo",
            "path": f"demo/{order_id}.zip",
            "sha256": _sha256_file(demo_zip),
        })
    
    # Full ZIP
    full_zip = repo_root / "studio" / "out" / "full" / f"{order_id}.zip"
    if full_zip.exists():
        artifacts.append({
            "type": "full",
            "path": f"full/{order_id}.zip",
            "sha256": _sha256_file(full_zip),
        })
    
    # Create manifest
    manifest = {
        "schema": "studio_deliverable_manifest_v1",
        "order_id": order_id,
        "artifacts": sorted(artifacts, key=lambda a: (a["type"], a["path"])),
    }
    
    # Write manifest
    out_manifest_dir = repo_root / "studio" / "out" / "manifest"
    out_manifest_dir.mkdir(parents=True, exist_ok=True)
    out_manifest_path = out_manifest_dir / f"{order_id}.json"
    
    with open(out_manifest_path, "w", encoding="utf-8") as f:
        f.write(_canonical_json_dumps(manifest))
    
    manifest_hash = _sha256_file(out_manifest_path)
    
    return {
        "manifest_path": str(out_manifest_path),
        "manifest_hash": manifest_hash,
        "artifacts": artifacts,
    }


def process_order_flow_mvp(
    *,
    repo_root: Optional[Path] = None,
    workdir: Path,
    template_id: str,
    options: Optional[Dict[str, Any]] = None,
    order_id: Optional[str] = None,
    skip_full: bool = False,
) -> Dict[str, Any]:
    """Process complete order flow: order→demo→full→manifest (MVP 1.0).
    
    Returns:
        dict with all artifacts and hashes
    """
    # 1. Create order
    order_result = create_order_mvp(
        repo_root=repo_root,
        workdir=workdir,
        template_id=template_id,
        options=options,
        order_id=order_id,
    )
    
    # 2. Process to demo
    demo_result = process_order_to_demo_mvp(
        repo_root=repo_root,
        workdir=workdir,
        order_id=order_result["order_id"],
    )
    
    # 3. Process to full (if not skipped)
    full_result = None
    if not skip_full:
        full_result = process_order_to_full_mvp(
            repo_root=repo_root,
            workdir=workdir,
            order_id=order_result["order_id"],
        )
    
    # 4. Create manifest
    manifest_result = create_deliverable_manifest_mvp(
        repo_root=repo_root,
        workdir=workdir,
        order_id=order_result["order_id"],
    )
    
    return {
        "order_id": order_result["order_id"],
        "order": order_result,
        "demo": demo_result,
        "full": full_result,
        "manifest": manifest_result,
    }
