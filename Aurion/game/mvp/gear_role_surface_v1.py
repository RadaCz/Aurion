"""Gear role surface v1 — project unitgear counts into squad roles (read-only)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

_SCHEMA = "gear_role_surface_v1"
_ROLES_PATH = Path(__file__).resolve().parents[1] / "content" / "gear" / "gear_roles_v1.json"


def _load_roles() -> Dict[str, Dict[str, Any]]:
    if not _ROLES_PATH.is_file():
        return {}
    doc = json.loads(_ROLES_PATH.read_text(encoding="utf-8"))
    roles = doc.get("roles") if isinstance(doc, dict) else {}
    return roles if isinstance(roles, dict) else {}


def _gear_key_from_unitgear_id(unitgear_id: str) -> str:
    uid = str(unitgear_id or "").strip()
    if uid.startswith("unitgear/"):
        return uid.split("/", 1)[1]
    return uid


def _match_role(gear_key: str, gear_to_role: Dict[str, str]) -> Optional[str]:
    if gear_key in gear_to_role:
        return gear_to_role[gear_key]
    for known_gk, role in gear_to_role.items():
        if known_gk in gear_key or gear_key in known_gk:
            return role
    return None


def compute_gear_by_role(
    unitgear_owned: Optional[Dict[str, int]] = None,
) -> Dict[str, int]:
    """Map owned unitgear items to role counts using gear_roles_v1.json."""
    owned = unitgear_owned if isinstance(unitgear_owned, dict) else {}
    roles = _load_roles()
    if not roles or not owned:
        return {}

    gear_to_role: Dict[str, str] = {}
    per_unit: Dict[str, int] = {}
    for role_name, spec in roles.items():
        if not isinstance(spec, dict):
            continue
        gk = str(spec.get("gear_key") or "").strip()
        if not gk:
            continue
        gear_to_role[gk] = str(role_name)
        try:
            per_unit[gk] = max(1, int(spec.get("gear_per_unit") or 1))
        except (TypeError, ValueError):
            per_unit[gk] = 1

    out: Dict[str, int] = {}
    for raw_key, raw_count in owned.items():
        try:
            count = int(raw_count or 0)
        except (TypeError, ValueError):
            count = 0
        if count <= 0:
            continue
        gk = _gear_key_from_unitgear_id(str(raw_key))
        role = _match_role(gk, gear_to_role)
        if not role:
            continue
        matched_gk = gk if gk in per_unit else next(
            (k for k in per_unit if k in gk or gk in k), gk
        )
        pu = per_unit.get(matched_gk, 1)
        units = count // max(1, pu)
        if units > 0:
            out[role] = out.get(role, 0) + units

    return {k: int(v) for k, v in sorted(out.items()) if int(v) > 0}


def build_gear_role_surface(
    *,
    unitgear_owned: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    by_role = compute_gear_by_role(unitgear_owned)
    total = sum(by_role.values())
    return {
        "schema": _SCHEMA,
        "gear_by_role": by_role,
        "total_equipped_roles": total,
        "visible": total > 0,
    }
