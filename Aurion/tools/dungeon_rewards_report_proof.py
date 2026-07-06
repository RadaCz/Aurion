"""tools.dungeon_rewards_report_proof

Dungeon Rewards Report Proof (V1)

Purpose
-------
Guarantee that dungeon-related report shapes are stable and deterministic:
  - dungeon_enter_<tx>.json (schema dungeon_enter_report_v1)
  - dungeon_<dungeon_id>.json (schema dungeon_report_v0)

This proof is schema/shape validation only. It does not execute game logic.

Output
------
reports/dungeon_rewards_report_proof.json with schema dungeon_rewards_report_proof_v1
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from aurion_core.canonical_json import canonical_dumps


_ALLOWED_ENTER_KEYS: Set[str] = {
    "schema",
    "ok",
    "tick",
    "player_id",
    "hero_id",
    "village_id",
    "x",
    "y",
    "dungeon_id",
    "template_key",
    "tier",
    "requires_key",
    "notes",
}

_ALLOWED_REPORT_KEYS: Set[str] = {
    "schema",
    "dungeon_id",
    "player_id",
    "tick",
    "template_key",
    "x",
    "y",
    "last_step_id",
    "last_choice",
    "last_roll",
    "last_outcome",
    "note",
    "tactic_used",
    "difficulty",
    "recommended_power",
    "party_power",
    "risk_ratio_milli",
    "risk_ratio",
    "squad_sent",
    "squad_losses",
    "loot",
    "items",
    "effects",
    "xp_gained",
    "fatigue_added",
    "wounds_added",
    "hero_xp_after",
    "hero_level_after",
    "hero_fatigue_after",
    "hero_wounds_after",
    "replay_ref",
}

# Hard-ban common nondeterminism fields.
_BANNED_KEYS: Set[str] = {
    "ts",
    "timestamp",
    "created_at",
    "updated_at",
    "datetime",
    "time",
}


def _read_json(path: Path) -> Optional[Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return None


def _contains_banned_keys(obj: Any) -> bool:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k) in _BANNED_KEYS:
                return True
            if _contains_banned_keys(v):
                return True
        return False
    if isinstance(obj, list):
        for it in obj:
            if _contains_banned_keys(it):
                return True
        return False
    return False


def export_dungeon_rewards_report_proof(*, work_root: Path) -> Dict[str, Any]:
    issues: List[Dict[str, Any]] = []
    reports_dir = work_root / "reports"

    enter_files: List[Path] = []
    report_files: List[Path] = []
    if reports_dir.is_dir():
        for p in sorted([pp for pp in reports_dir.iterdir() if pp.is_file()], key=lambda pp: pp.name):
            n = p.name
            if n.startswith("dungeon_enter_") and n.endswith(".json"):
                enter_files.append(p)
            elif n.startswith("dungeon_dungeon_") and n.endswith(".json"):
                report_files.append(p)

    # Validate dungeon_enter reports (if present).
    for p in enter_files:
        obj = _read_json(p)
        if not isinstance(obj, dict):
            issues.append({"code": "invalid_json", "path": f"reports/{p.name}"})
            continue
        if str(obj.get("schema") or "") != "dungeon_enter_report_v1":
            issues.append({"code": "schema_mismatch", "path": f"reports/{p.name}", "schema": str(obj.get("schema") or "")})
        extra = sorted([k for k in obj.keys() if k not in _ALLOWED_ENTER_KEYS])
        if extra:
            issues.append({"code": "extra_keys", "path": f"reports/{p.name}", "extra": extra})
        missing = sorted([k for k in _ALLOWED_ENTER_KEYS if k not in obj])
        if missing:
            issues.append({"code": "missing_keys", "path": f"reports/{p.name}", "missing": missing})
        if _contains_banned_keys(obj):
            issues.append({"code": "banned_key_present", "path": f"reports/{p.name}"})

    # Validate dungeon resolved reports (if present).
    for p in report_files:
        obj = _read_json(p)
        if not isinstance(obj, dict):
            issues.append({"code": "invalid_json", "path": f"reports/{p.name}"})
            continue
        if str(obj.get("schema") or "") != "dungeon_report_v0":
            issues.append({"code": "schema_mismatch", "path": f"reports/{p.name}", "schema": str(obj.get("schema") or "")})
        extra = sorted([k for k in obj.keys() if k not in _ALLOWED_REPORT_KEYS])
        if extra:
            issues.append({"code": "extra_keys", "path": f"reports/{p.name}", "extra": extra})
        missing = sorted([k for k in _ALLOWED_REPORT_KEYS if k not in obj])
        if missing:
            issues.append({"code": "missing_keys", "path": f"reports/{p.name}", "missing": missing})
        if _contains_banned_keys(obj):
            issues.append({"code": "banned_key_present", "path": f"reports/{p.name}"})

    report = {
        "schema": "dungeon_rewards_report_proof_v1",
        "ok": len(issues) == 0,
        "issues": issues,
        "validated": {
            "dungeon_enter_reports": len(enter_files),
            "dungeon_reports": len(report_files),
        },
    }

    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "dungeon_rewards_report_proof.json").write_text(canonical_dumps(report), encoding="utf-8")
    return report
