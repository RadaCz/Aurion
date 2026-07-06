from __future__ import annotations

import json
import os
from typing import Dict

from aurion_core.canonical_json import canonical_dumps


def studio_entitlements_path(*, workdir: str) -> str:
    return os.path.join(workdir, ".aurion", "status", "studio_entitlements.json")


def read_studio_entitlements(*, workdir: str) -> Dict[str, object]:
    p = studio_entitlements_path(workdir=workdir)
    try:
        if not os.path.isfile(p):
            return {}
        obj = json.loads(open(p, "r", encoding="utf-8").read())
        if isinstance(obj, dict):
            return obj
        return {}
    except (OSError, UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
        return {}


def write_studio_entitlements(*, workdir: str, entitlements: Dict[str, object]) -> None:
    p = studio_entitlements_path(workdir=workdir)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(canonical_dumps(entitlements))
    os.replace(tmp, p)


def set_entitlement_paid(*, workdir: str, order_id: str, paid: bool) -> Dict[str, object]:
    ent = read_studio_entitlements(workdir=workdir)
    if not isinstance(ent, dict):
        ent = {}
    rec = {
        "paid": bool(paid),
        "stage_allowed": ["DEMO_READY", "FULL_READY"] if bool(paid) else ["DEMO_READY"],
    }
    ent[str(order_id)] = rec
    write_studio_entitlements(workdir=workdir, entitlements=ent)
    return rec
