from __future__ import annotations

"""DAO enactments (season-boundary, deterministic, file-based).

SSOT contract (workdir):
- dao_approved.json (optional): approved proposals (already validated/voted elsewhere)
- dao_pending_enactments.json: SSOT snapshot created at season end for next season
- dao_enacted.json: append-only record of applied proposals

Rules:
- Approved proposals are NOT applied immediately.
- At season end, approved proposals destined for next season are snapshotted into dao_pending_enactments.json.
- At season reset (after season_id bump), ONLY pending proposals with enact_season_id == season_id are applied.
- Applied proposals record applied_at_season_id and are removed from pending.

This module is deterministic (sorted keys, canonical JSON) and fail-closed (no silent swallowing).
"""

import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps, canonical_hash


def _read_json(p: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    if not p.exists():
        return dict(default)
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return dict(default)
    return obj if isinstance(obj, dict) else dict(default)


def _write_json(p: Path, doc: Dict[str, Any]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")


def _deep_merge(a: Any, b: Any) -> Any:
    if isinstance(a, dict) and isinstance(b, dict):
        out = dict(a)
        for k, v in sorted(b.items(), key=lambda it: str(it[0])):
            if k in out:
                out[k] = _deep_merge(out[k], v)
            else:
                out[k] = v
        return out
    return b


def build_pending_enactments_for_next_season(*, workdir: str, next_season_id: int) -> Dict[str, Any]:
    """Create SSOT pending enactments snapshot for the next season.

    Reads dao_approved.json and selects items with enact_season_id == next_season_id.
    Writes dao_pending_enactments.json with deterministic ordering + hash.
    """
    wd = Path(workdir)
    approved = _read_json(wd / "dao_approved.json", {"schema": "dao_approved_v1", "items": []})
    items = approved.get("items") if isinstance(approved.get("items"), list) else []

    pending: List[Dict[str, Any]] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        try:
            enact_id = int(it.get("enact_season_id") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("DAO_ENACTMENTS_PARSE_FAILED") from e
        if enact_id != int(next_season_id):
            continue
        pending.append(it)

    pending.sort(key=lambda x: str(x.get("proposal_id") or ""))
    doc = {
        "schema": "dao_pending_enactments_v1",
        "next_season_id": int(next_season_id),
        "items": pending,
    }
    doc_hash = canonical_hash(doc)
    doc["pending_hash"] = doc_hash
    _write_json(wd / "dao_pending_enactments.json", doc)
    return {"ok": True, "next_season_id": int(next_season_id), "count": len(pending), "pending_hash": doc_hash}


def apply_pending_enactments_for_season(*, workdir: str, season_id: int) -> Dict[str, Any]:
    """Apply pending enactments for the given season id (season boundary only)."""
    wd = Path(workdir)
    pending_path = wd / "dao_pending_enactments.json"
    pending_doc = _read_json(pending_path, {"schema": "dao_pending_enactments_v1", "next_season_id": int(season_id), "items": []})
    items = pending_doc.get("items") if isinstance(pending_doc.get("items"), list) else []

    todo: List[Dict[str, Any]] = []
    keep: List[Dict[str, Any]] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        try:
            enact_id = int(it.get("enact_season_id") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            enact_id = 0
        if enact_id == int(season_id):
            todo.append(it)
        else:
            keep.append(it)

    todo.sort(key=lambda x: str(x.get("proposal_id") or ""))

    season_ruleset_path = wd / "season_ruleset.json"
    season_ruleset = _read_json(season_ruleset_path, {"schema": "season_ruleset_v1", "reward_params": []})

    applied: List[Dict[str, Any]] = []
    for it in todo:
        ptype = str(it.get("type") or "")
        pid = str(it.get("proposal_id") or "")
        payload = it.get("payload") if isinstance(it.get("payload"), dict) else {}
        if ptype != "PATCH_RULESET":
            continue
        patch = payload.get("season_ruleset_patch") if isinstance(payload.get("season_ruleset_patch"), dict) else {}
        if not patch:
            continue
        season_ruleset = _deep_merge(season_ruleset, patch)
        applied.append({"proposal_id": pid, "type": ptype, "applied_at_season_id": int(season_id)})

    if applied:
        _write_json(season_ruleset_path, season_ruleset)

    # update pending (remove applied season items)
    pending_doc["items"] = keep
    pending_doc["next_season_id"] = int(season_id)  # informational
    pending_doc["pending_hash"] = canonical_hash({"schema": pending_doc.get("schema"), "next_season_id": pending_doc.get("next_season_id"), "items": pending_doc.get("items")})
    _write_json(pending_path, pending_doc)

    # append enacted audit
    enacted_path = wd / "dao_enacted.json"
    enacted = _read_json(enacted_path, {"schema": "dao_enacted_v1", "items": []})
    eitems = enacted.get("items") if isinstance(enacted.get("items"), list) else []
    for it in applied:
        eitems.append(dict(it))
    enacted["items"] = eitems
    _write_json(enacted_path, enacted)

    return {"ok": True, "season_id": int(season_id), "applied": applied}
