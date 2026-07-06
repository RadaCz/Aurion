
"""
Studio Intake (deterministic, file-based)

Commands:
  create_order(workdir, order_id, demo_template, full_template, options, overwrite=False)
  confirm_payment(workdir, order_id, provider="stripe", amount="0", currency="USD", overwrite=False)

No timestamps. All JSON saved with sort_keys=True.
"""
import os, json
from aurion_core.canonical_json import canonical_dumps
import hashlib

from .validators import validate_order


def deterministic_order_id(user_id: str, template_id: str, options: dict) -> str:
    """Derive a deterministic order_id from (user_id, template_id, options).

    This is used by the HTTP/UI intake when Order ID is left empty.

    Notes:
    - No timestamps / randomness.
    - We hash a canonical JSON payload (sort_keys=True) and use a short hex prefix.
    """
    payload = {
        "user_id": str(user_id or ""),
        "template_id": str(template_id or ""),
        "options": options or {},
    }
    canon = canonical_dumps(payload)
    h = hashlib.sha256(canon.encode("utf-8")).hexdigest()
    # Keep it readable but collision-resistant enough for local SaaS usage.
    prefix = (str(user_id or "anon") + "_") if user_id else "anon_"
    return f"{prefix}{template_id}_{h[:12]}"


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)

def create_order(workdir, order_id, demo_template="python_cli", full_template="python_cli", options=None, overwrite=False, product_id=None):
    # Ensure canonical workdir layout (kept minimal & deterministic)
    for d in ("orders", "outputs", "payments", "exports", "runs", "audit"):
        os.makedirs(os.path.join(workdir, d), exist_ok=True)

    options = options or {}

    # If product_id is not provided, select a deterministic default product that supports the chosen templates.
    # This keeps legacy/template-based flows working while enabling the Product Contract V1 where possible.
    if product_id is None:
        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        catalog_path = os.path.join(repo_root, "studio", "catalog_v1.json")
        try:
            with open(catalog_path, "r", encoding="utf-8") as f:
                catalog_obj = json.load(f)
        except (OSError, ValueError, json.JSONDecodeError):
            catalog_obj = None

        candidates = []
        if isinstance(catalog_obj, dict):
            items = catalog_obj.get("products")
            if isinstance(items, list):
                for it in items:
                    if not isinstance(it, dict):
                        continue
                    pid = it.get("id")
                    allowed = it.get("allowed_templates")
                    if not isinstance(pid, str) or not pid.strip():
                        continue
                    if not isinstance(allowed, list):
                        continue
                    # Require that both demo and full templates are allowed (stable, deterministic rule).
                    if demo_template in allowed and full_template in allowed:
                        candidates.append(pid)
        if candidates:
            product_id = sorted(candidates)[0]
    path = os.path.join(workdir, "orders", f"{order_id}.json")
    if (not overwrite) and os.path.exists(path):
        return path

    order = {
        "order_id": order_id,
        "status": "NEW",
        "customer_id": "cust_demo",
        "order_data": {
            "demo_spec": {"template_id": demo_template, "options": options},
            "full_spec": {"template_id": full_template, "options": options},
        },
        "created_at": "",
        "updated_at": "",
    }
    if product_id is not None:
        pid = str(product_id)
        order["order_data"]["product_id"] = pid

        # Product Contract V1: snapshot the relevant product block from the repo's catalog.
        # This is additive and does not change any machine/payment status flow.
        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        catalog_path = os.path.join(repo_root, "studio", "catalog_v1.json")
        try:
            with open(catalog_path, "r", encoding="utf-8") as f:
                catalog_obj = json.load(f)
        except (OSError, ValueError, json.JSONDecodeError):
            catalog_obj = None

        product_block = None
        if isinstance(catalog_obj, dict):
            items = catalog_obj.get("products")
            if isinstance(items, list):
                for it in items:
                    if isinstance(it, dict) and it.get("id") == pid:
                        product_block = it
                        break

        if isinstance(product_block, dict):
            # Store only the product block (not the whole catalog) for determinism and compactness.
            snap_bytes = json.dumps(product_block, sort_keys=True, indent=2).encode("utf-8")
            order["order_data"]["catalog_snapshot"] = product_block
            order["order_data"]["catalog_snapshot_sha256"] = hashlib.sha256(snap_bytes).hexdigest()

    # Hard validation (fail-fast, no silent acceptance)
    validate_order(order)

    _write_json(path, order)
    return path


def create_order_from_template(workdir, order_id, template_id, options=None, overwrite=False, product_id=None):
    """Convenience wrapper: same template for demo & full."""
    return create_order(
        workdir,
        order_id,
        demo_template=template_id,
        full_template=template_id,
        options=options,
        overwrite=overwrite,
        product_id=product_id,
    )

def confirm_payment(workdir, order_id, provider="stripe", amount="0", currency="USD", overwrite=False):
    # Ensure canonical workdir layout
    for d in ("orders", "outputs", "payments", "exports", "runs", "audit"):
        os.makedirs(os.path.join(workdir, d), exist_ok=True)

    path = os.path.join(workdir, "payments", f"{order_id}.json")
    if (not overwrite) and os.path.exists(path):
        return path

    payment = {
        "order_id": order_id,
        "status": "PAID",
        "provider": provider,
        "amount": str(amount),
        "currency": currency,
    }
    _write_json(path, payment)
    return path
