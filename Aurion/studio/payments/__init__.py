"""Payment adapters (Stripe-like via plugin interface, deterministic logs)."""

from __future__ import annotations

import json
import os
from dataclasses import asdict

from .adapters import get_adapter


def _atomic_write_text(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def _entitlements_path(workdir: str) -> str:
    return os.path.join(workdir, ".aurion", "status", "studio_entitlements.json")


def _mark_paid_entitlement(workdir: str, order_id: str) -> None:
    """Runtime-only entitlement marker: order_id => paid + allowed stages."""
    p = _entitlements_path(workdir)
    try:
        ent = {}
        if os.path.isfile(p):
            obj = json.loads(open(p, "r", encoding="utf-8").read())
            if isinstance(obj, dict):
                ent = obj
        ent[str(order_id)] = {"paid": True, "stage_allowed": ["DEMO_READY", "FULL_READY"]}
        _atomic_write_text(p, json.dumps(ent, sort_keys=True, separators=(",", ":")))
    except (OSError, UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
        return


def _append_event(workdir: str, event: dict) -> None:
    """Append a deterministic event line (no timestamps)."""
    pdir = os.path.join(workdir, "payments")
    os.makedirs(pdir, exist_ok=True)
    path = os.path.join(pdir, "events.jsonl")
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")


def process_payment(workdir: str, order_id: str, adapter: str = "local_marker", payload=None) -> dict:
    if payload is None:
        payload = {}
    ad = get_adapter(adapter)
    res = ad.process(workdir, order_id=order_id, payload=payload)
    # Deterministic audit log.
    event = {
        "kind": "payment",
        "adapter": ad.adapter_id,
        "order_id": order_id,
        "result": res,
    }
    _append_event(workdir, event)
    status = str((res.get("status") if isinstance(res, dict) else "") or "").upper()
    if status in ("PAID", "OK", "CONFIRMED"):
        _mark_paid_entitlement(workdir, order_id)
    return res
