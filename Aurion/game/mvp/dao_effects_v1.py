from __future__ import annotations

"""DAO effects preview + application helpers (v1, deterministic, additive).

Goal
----
Provide a *belief-grade* description of what a DAO proposal will do *after it is
approved*, without changing the existing vote/tally mechanics.

This module is intentionally conservative:
 - Deterministic: stable sorting, canonical JSON writes.
 - Additive: existing endpoints can keep returning their previous fields.
 - No time / randomness / environment dependence.

Effect format
-------------
Each effect is a dict:
  {"op": "set_param", "key": "pvp.protection_ticks", "value": 6000}

Only a small subset is supported for now (params proposals). Unknown proposal
kinds return an empty list.
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from aurion_core.canonical_json import canonical_dumps


def effects_for_proposal(proposal: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Compute a deterministic, machine-readable preview of proposal effects."""
    kind = str(proposal.get("kind") or "")
    payload = proposal.get("payload") if isinstance(proposal.get("payload"), dict) else {}

    effects: List[Dict[str, Any]] = []

    if kind == "params":
        params = payload.get("params") if isinstance(payload.get("params"), dict) else {}
        # Stable ordering: sort keys as strings
        for k in sorted(params.keys(), key=lambda x: str(x)):
            v = params.get(k)
            effects.append({"op": "set_param", "key": str(k), "value": v})

    # Unknown kinds: empty effects (explicit, deterministic)
    return effects


def effects_preview_lines(effects: List[Dict[str, Any]]) -> List[str]:
    """Human-readable preview lines (deterministic)."""
    lines: List[str] = []
    for e in effects:
        op = str(e.get("op") or "")
        if op == "set_param":
            k = str(e.get("key") or "")
            v = e.get("value")
            lines.append(f"Set {k} = {v!r}.")
        else:
            lines.append(f"Effect: {op}.")
    return lines


def _read_json(path: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    if not path.exists():
        return dict(default)
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return dict(default)
    return obj if isinstance(obj, dict) else dict(default)


def _write_json(path: Path, doc: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")


def apply_effects_to_world(*, workdir: str, effects: List[Dict[str, Any]], audit_tag: str) -> Dict[str, Any]:
    """Apply effects into world.json (additive) and record an audit trail.

    This is a conservative "world state" integration point:
    - Updates world["dao"]["params"] for set_param ops.
    - Appends a short audit record to world["dao"]["applied"].
    - If world.json is missing/invalid, returns ok=False (explicit).
    """
    wd = Path(workdir)
    world_path = wd / "world.json"
    world = _read_json(world_path, {})
    if not world:
        return {"ok": False, "error": "world_missing_or_invalid"}

    dao = world.get("dao") if isinstance(world.get("dao"), dict) else {}
    params = dao.get("params") if isinstance(dao.get("params"), dict) else {}
    applied = dao.get("applied") if isinstance(dao.get("applied"), list) else []

    changed: List[Dict[str, Any]] = []
    for e in effects:
        if str(e.get("op") or "") != "set_param":
            continue
        k = str(e.get("key") or "")
        if not k:
            continue
        params[k] = e.get("value")
        changed.append({"op": "set_param", "key": k, "value": e.get("value")})

    applied.append({"tag": str(audit_tag), "effects": changed})
    dao["params"] = params
    dao["applied"] = applied
    world["dao"] = dao

    _write_json(world_path, world)
    return {"ok": True, "applied": changed, "audit_tag": str(audit_tag)}
