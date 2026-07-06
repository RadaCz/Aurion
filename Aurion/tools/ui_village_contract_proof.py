from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Set

from aurion_core.canonical_json import canonical_dumps


_REQUIRED_REASON_CODES: List[str] = [
    "village_upgrade_bad_payload",
    "missing_village_id",
    "missing_building_id",
    "no_village",
    "village_not_owned",
    "village_upgrade_already_in_progress",
    "building_unknown",
    "building_max_level_reached",
    "not_enough_resources",
]


_ALLOWED_TOP_LEVEL_KEYS: Set[str] = {
    # tile_explain surface needed for the Village panel
    "village_id",
    "village_state_hint",
    "village_upgrade_options",
    # location-gate (off-tile => no upgrade CTA)
    "player_xy",
}


_ALLOWED_HINT_KEYS: Set[str] = {
    "schema",
    "village_id",
    "tick",
    "buildings",
    "upgrade",
    # Legacy/compat: production projection can still be served directly as a
    # hint (production_hint_v2) for some UI paths.
    "production",
    # Unified village panel projection (SSOT), used by map UI to render
    # production + upgrade/research/alchemy sections deterministically.
    "village_panel",
}


_ALLOWED_UPGRADE_KEYS: Set[str] = {
    "active",
    "building_id",
    "to_level",
    "finish_tick",
    "job_id",
}


def _extract_ui_village_section(js: str) -> str:
    # We only audit the "Village preview" block inside the tile info panel.
    # This keeps the proof scoped to the village UI surface, not the entire map UI.
    m = re.search(r"\n\s*//\s*Village\s+preview\b", js)
    if not m:
        return ""
    start = m.start()
    # Stop at the next PART marker, or end of file.
    # NOTE: PART markers in UI files use formats like:
    #   // PART 2B: ...
    # The trailing ':' is followed by whitespace, so do NOT use a word-boundary after ':'.
    m2 = re.search(r"\n\s*//\s*PART\s+\d+[A-Za-z]*\s*:", js[m.end() :])
    if not m2:
        return js[start:]
    end = m.end() + m2.start()
    return js[start:end]


def _extract_data_keys(js_section: str) -> Set[str]:
    keys: Set[str] = set()
    for m in re.finditer(r"\bdata\.([A-Za-z_][A-Za-z0-9_]*)\b", js_section):
        keys.add(m.group(1))
    return keys


def _extract_hint_keys(js_section: str) -> Set[str]:
    keys: Set[str] = set()
    # capture village_state_hint.<key>
    for m in re.finditer(r"\bvillage_state_hint\.([A-Za-z_][A-Za-z0-9_]*)\b", js_section):
        keys.add(m.group(1))
    # capture hint.<key> in the Village block (best-effort)
    for m in re.finditer(r"\bhint\.([A-Za-z_][A-Za-z0-9_]*)\b", js_section):
        keys.add(m.group(1))
    return keys


def _extract_upgrade_keys(js_section: str) -> Set[str]:
    keys: Set[str] = set()
    for m in re.finditer(r"\bup\.([A-Za-z_][A-Za-z0-9_]*)\b", js_section):
        keys.add(m.group(1))
    return keys


def export_ui_village_contract_proof(*, repo_root: Path, work_root: Path) -> None:
    report: Dict[str, Any] = {
        "schema": "ui_village_contract_proof_v1",
        "ok": True,
        "violations_total": 0,
        "violations": [],
        "required_reason_codes": list(_REQUIRED_REASON_CODES),
        "variants": [],
    }

    reasons_path = repo_root / "game" / "content" / "ui" / "reasons_v1.json"
    try:
        reasons = json.loads(reasons_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        reasons = {}
    # Contract: reasons are stored under "reasons" (ui_reasons_v1), but accept
    # legacy key "codes" to fail-closed during transitions.
    codes = None
    if isinstance(reasons, dict):
        if isinstance(reasons.get("reasons"), dict):
            codes = reasons.get("reasons")
        elif isinstance(reasons.get("codes"), dict):
            codes = reasons.get("codes")
    missing_codes: List[str] = []
    if not isinstance(codes, dict):
        missing_codes = list(_REQUIRED_REASON_CODES)
    else:
        for c in _REQUIRED_REASON_CODES:
            if c not in codes:
                missing_codes.append(c)
    if missing_codes:
        report["ok"] = False
        report["violations"].append({"kind": "missing_reason_codes", "missing": missing_codes})

    ui_variants = [
        ("web", repo_root / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_map.js"),
        ("telegram", repo_root / "clients" / "telegram_mini_app" / "static" / "ui" / "modules" / "ui_map.js"),
    ]

    for variant, js_path in ui_variants:
        v: Dict[str, Any] = {"variant": variant, "path": str(js_path.relative_to(repo_root)), "ok": True, "issues": []}
        try:
            js = js_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            v["ok"] = False
            v["issues"].append({"kind": "ui_file_missing_or_unreadable"})
            report["ok"] = False
            report["variants"].append(v)
            continue

        sec = _extract_ui_village_section(js)
        used_top = _extract_data_keys(sec)
        used_hint = _extract_hint_keys(sec)
        used_up = _extract_upgrade_keys(sec)

        # Enforce: the village UI surface may only read a small, explicit subset of tile_explain.
        for k in sorted([k for k in used_top if isinstance(k, str)]):
            if k not in _ALLOWED_TOP_LEVEL_KEYS:
                v["ok"] = False
                v["issues"].append({"kind": "top_level_key_not_allowed", "key": k})

        for k in sorted([k for k in used_hint if k not in _ALLOWED_HINT_KEYS]):
            v["ok"] = False
            v["issues"].append({"kind": "village_state_hint_key_not_allowed", "key": k})

        for k in sorted([k for k in used_up if k not in _ALLOWED_UPGRADE_KEYS]):
            v["ok"] = False
            v["issues"].append({"kind": "village_upgrade_hint_key_not_allowed", "key": k})

        v["used"] = {
            "data_keys": sorted(used_top),
            "hint_keys": sorted(used_hint),
            "upgrade_keys": sorted(used_up),
        }
        report["variants"].append(v)
        if not v["ok"]:
            report["ok"] = False

    report["violations_total"] = int(len(report.get("violations") or [])) + int(
        sum(1 for v in report.get("variants") or [] if isinstance(v, dict) and v.get("ok") is not True)
    )

    out_dir = work_root / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "ui_village_contract_proof.json").write_text(
        canonical_dumps(report),
        encoding="utf-8",
    )
