
"""
Studio pipeline (deterministic, file-based)

Directory layout (suggested):
  workdir/
    orders/
      <order_id>.json
    outputs/
      <order_id>/demo.json
      <order_id>/full.json
    payments/
      <order_id>.json
    studio_ledger.json

Rules:
- No timestamps.
- Process orders in deterministic order (sorted filenames).
- Update order status deterministically.
"""
import os, json
from pathlib import Path

from studio.generators import ensure_project_generated, apply_project_patches
from studio.validators import validate_order, ValidationError


def _load_json(path):
    # Accept UTF-8 with optional BOM (common on Windows PowerShell).
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)

def _save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)

def _append_ledger(ledger_path, entry):
    ledger = []
    if os.path.exists(ledger_path):
        ledger = _load_json(ledger_path)
    ledger.append(entry)
    _save_json(ledger_path, ledger)

def list_orders(workdir):
    orders_dir = os.path.join(workdir, "orders")
    if not os.path.isdir(orders_dir):
        return []
    # deterministic
    return sorted([str(Path(orders_dir) / fn) for fn in os.listdir(orders_dir) if fn.lower().endswith(".json")])

def ensure_demo(workdir, order):
    out = os.path.join(workdir, "outputs", order["order_id"], "demo.json")
    demo = {
        "order_id": order["order_id"],
        "kind": "demo",
        "template_id": order.get("order_data", {}).get("demo_spec", {}).get("template_id", "unknown"),
        "options": order.get("order_data", {}).get("demo_spec", {}).get("options", {}),
    }
    if os.path.exists(out):
        try:
            existing = json.loads(Path(out).read_text(encoding="utf-8"))
            if existing.get("template_id") == demo.get("template_id") and existing.get("options") == demo.get("options"):
                return out
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
            # If the file is corrupted/unreadable, overwrite deterministically.
            pass
    _save_json(out, demo)
    return out

def ensure_full(workdir, order):
    out_dir = os.path.join(workdir, "outputs", order["order_id"])
    out = os.path.join(out_dir, "full.json")
    project_dir = os.path.join(out_dir, "project")

    desired_template_id = _safe_get(order, "order_data", "full_spec", "template_id", default="unknown")
    desired_options = _safe_get(order, "order_data", "full_spec", "options", default={})

    # Idempotency, but strict: if the order was re-intaked with a different
    # template/options, we must rebuild FULL outputs.
    if os.path.exists(out):
        try:
            existing = _load_json(out)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
            existing = None
        if isinstance(existing, dict):
            if existing.get("template_id") != desired_template_id or existing.get("options") != desired_options:
                # Reset FULL artifacts deterministically (no timestamps).
                try:
                    os.remove(out)
                except FileNotFoundError:
                    pass
                try:
                    import shutil
                    shutil.rmtree(project_dir)
                except FileNotFoundError:
                    pass
        # Ensure scaffold exists for the current spec.
        if not os.path.isdir(project_dir) or not os.path.exists(os.path.join(project_dir, ".generated")):
            ensure_project_generated(project_dir, template_id=desired_template_id, options=desired_options)
        # If we didn't reset, FULL json is still valid.
        if os.path.exists(out):
            return out
    full = {
        "order_id": order["order_id"],
        "kind": "full",
        "template_id": desired_template_id,
        "options": desired_options,
    }
    _save_json(out, full)

    # Materialize a concrete project scaffold for FULL deliverables.
    ensure_project_generated(project_dir, template_id=full["template_id"], options=full.get("options", {}))

    # Optional deterministic patching (customer refinement).
    patches_dir = os.path.join(workdir, "patches", order["order_id"])
    patch_files = []
    if os.path.isdir(patches_dir):
        for fn in sorted(os.listdir(patches_dir)):
            if fn.lower().endswith(".json"):
                patch_files.append(Path(patches_dir) / fn)
    if patch_files:
        apply_project_patches(Path(project_dir), patch_files)


def _safe_get(dct, *keys, default=None):
    cur = dct
    for k in keys:
        if not isinstance(cur, dict) or k not in cur:
            return default
        cur = cur[k]
    return cur

def payment_present(workdir, order_id):
    return os.path.exists(os.path.join(workdir, "payments", f"{order_id}.json"))

def process_all(workdir):
    ledger_path = os.path.join(workdir, "studio_ledger.json")
    processed = 0
    for opath in list_orders(workdir):
        order = _load_json(opath)
        try:
            validate_order(order)
        except ValidationError as e:
            oid = order.get("order_id") or os.path.splitext(os.path.basename(opath))[0]
            order["order_id"] = oid
            order["status"] = "FAILED_VALIDATION"
            order["error"] = {"code": e.code, "message": e.message}
            _save_json(opath, order)
            _append_ledger(ledger_path, {"event":"FAILED_VALIDATION","order_id":oid,"error":{"code":e.code,"message":e.message}})
            processed += 1
            continue
        oid = order.get("order_id") or os.path.splitext(os.path.basename(opath))[0]
        order["order_id"] = oid
        status = order.get("status", "NEW")

        if status == "NEW":
            ensure_demo(workdir, order)
            # Product behavior: after demo, the next required step is payment.
            order["status"] = "PAYMENT_REQUIRED"
            _save_json(opath, order)
            _append_ledger(ledger_path, {"event":"PAYMENT_REQUIRED","order_id":oid})
            processed += 1
            continue

        if status in ("DEMO_READY", "PAYMENT_REQUIRED"):
            if payment_present(workdir, oid):
                ensure_full(workdir, order)
                order["status"] = "FULL_READY"
                _save_json(opath, order)
                _append_ledger(ledger_path, {"event":"FULL_READY","order_id":oid})
                processed += 1
            continue

    return {"status":"ok", "orders_processed": processed}
