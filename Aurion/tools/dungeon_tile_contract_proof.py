"""tools.dungeon_tile_contract_proof

Dungeon Tile Contract Proof (V1)

Validate that BOTH map UIs (web + telegram) only consume allowlisted keys for dungeon tile info.

Static proof only: parses ui_map.js and extracts reads.

Output: reports/dungeon_tile_contract_proof.json (schema dungeon_tile_contract_proof_v1)
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Set

from aurion_core.canonical_json import canonical_dumps


_ALLOWED_TOP_LEVEL_KEYS: Set[str] = {
    "dungeon",
    "dungeon_result",
    "poi",
    "notes",
    "actions",
    "tile_xy",
    "tile",
    "seen",
    "scanned",
}

_ALLOWED_DUNGEON_KEYS: Set[str] = {
    "tier",
    "requires_key",
    "required_key_item_id",
    "has_key",
    "at_tile",
    "human_hint",
}

_ALLOWED_DUNGEON_RESULT_KEYS: Set[str] = {
    "schema",
    "kind",
    "tick",
    "dungeon_id",
    "ok",
    "requires_key",
    "human_hint",
    "loot",
    "items",
}


def _extract_data_reads(js_text: str) -> Set[str]:
    out: Set[str] = set()
    for m in re.finditer(r"\bdata\.([A-Za-z_][A-Za-z0-9_]*)\b", js_text):
        out.add(str(m.group(1)))
    for m in re.finditer(r"\bdata\[['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\]", js_text):
        out.add(str(m.group(1)))
    return out


def _extract_object_member_reads(js_text: str, obj_name: str) -> Set[str]:
    out: Set[str] = set()
    pat = rf"\b{re.escape(obj_name)}\.([A-Za-z_][A-Za-z0-9_]*)\b"
    for m in re.finditer(pat, js_text):
        out.add(str(m.group(1)))
    pat2 = rf"\b{re.escape(obj_name)}\[['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\]"
    for m in re.finditer(pat2, js_text):
        out.add(str(m.group(1)))
    return out


def export_dungeon_tile_contract_proof(*, repo_root: Path, work_root: Path) -> Dict[str, Any]:
    issues: List[Dict[str, Any]] = []

    ui_paths = [
        ("web", repo_root / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_map.js"),
        ("telegram", repo_root / "clients" / "telegram_mini_app" / "static" / "ui" / "modules" / "ui_map.js"),
    ]

    found: Dict[str, Any] = {"variants": []}

    for variant, ui_path in ui_paths:
        if not ui_path.is_file():
            issues.append({"code": "missing_ui_map", "variant": variant, "path": str(ui_path)})
            continue

        js = ui_path.read_text(encoding="utf-8")

        data_reads = _extract_data_reads(js)
        surface_reads = {k for k in data_reads if k in ("dungeon", "dungeon_result")}
        for k in sorted(surface_reads):
            if k not in _ALLOWED_TOP_LEVEL_KEYS:
                issues.append({"code": "top_level_key_not_allowlisted", "variant": variant, "key": k})

        dungeon_member_reads: Set[str] = set()
        if "data.dungeon" in js or "data['dungeon']" in js or "data[\"dungeon\"]" in js:
            dungeon_member_reads = _extract_object_member_reads(js, "data.dungeon")
        for k in sorted(dungeon_member_reads):
            if k not in _ALLOWED_DUNGEON_KEYS:
                issues.append({"code": "dungeon_key_not_allowlisted", "variant": variant, "key": k})

        dr_member_reads: Set[str] = set()
        if "data.dungeon_result" in js or "data['dungeon_result']" in js or "data[\"dungeon_result\"]" in js:
            dr_member_reads = _extract_object_member_reads(js, "data.dungeon_result")
        for k in sorted(dr_member_reads):
            if k not in _ALLOWED_DUNGEON_RESULT_KEYS:
                issues.append({"code": "dungeon_result_key_not_allowlisted", "variant": variant, "key": k})

        found["variants"].append({
            "variant": variant,
            "path": str(ui_path),
            "top_level": sorted(surface_reads),
            "dungeon": sorted(dungeon_member_reads),
            "dungeon_result": sorted(dr_member_reads),
        })

    report: Dict[str, Any] = {
        "schema": "dungeon_tile_contract_proof_v1",
        "ok": len(issues) == 0,
        "issues": issues,
        "allow": {
            "top_level": sorted(list(_ALLOWED_TOP_LEVEL_KEYS)),
            "dungeon": sorted(list(_ALLOWED_DUNGEON_KEYS)),
            "dungeon_result": sorted(list(_ALLOWED_DUNGEON_RESULT_KEYS)),
        },
        "found": found,
    }

    (work_root / "reports").mkdir(parents=True, exist_ok=True)
    (work_root / "reports" / "dungeon_tile_contract_proof.json").write_text(canonical_dumps(report), encoding="utf-8")
    return report


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--work-root", required=True)
    args = ap.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    export_dungeon_tile_contract_proof(repo_root=repo_root, work_root=Path(str(args.work_root)))
