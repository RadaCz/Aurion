"""tools.dungeon_rewards_catalog_proof

Dungeon Rewards Catalog Proof (V1)

Purpose
-------
Prove that dungeon reward item drops reference only keys that exist in the live catalogs:
  - type == "scroll"     -> key must be present in game/content/magic/spells_v1.json (scroll_key)
  - type == "perk_token" -> key must be present in game/content/heroes/perks_v1.json (perks keys)
  - type == "tech_note"  -> key must be present in game/content/research/tech_v1.json (tech keys)

This proof is intentionally shallow and deterministic:
  - no engine execution
  - no time/random/uuid
  - report-only validation of existing reports/dungeon_*.json

Output
------
reports/dungeon_rewards_catalog_proof.json with schema dungeon_rewards_catalog_proof_v1
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from aurion_core.canonical_json import canonical_dumps


_ALLOWED_ITEM_TYPES: Set[str] = {
    "salvage",
    "blueprint",
    "equipment_stub",
    "key",
    "scroll",
    "perk_token",
    "tech_note",
}


def _read_json(path: Path) -> Optional[Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return None


def _load_spell_scroll_keys(repo_root: Path) -> Set[str]:
    p = repo_root / "game" / "content" / "magic" / "spells_v1.json"
    obj = _read_json(p)
    spells = obj.get("spells") if isinstance(obj, dict) else None
    out: Set[str] = set()
    if isinstance(spells, dict):
        for sid in list(spells.keys()):
            sdef = spells.get(sid)
            if isinstance(sdef, dict):
                sk = str(sdef.get("scroll_key") or "").strip()
                if sk:
                    out.add(sk)
    return out


def _load_perk_ids(repo_root: Path) -> Set[str]:
    p = repo_root / "game" / "content" / "heroes" / "perks_v1.json"
    obj = _read_json(p)
    perks = obj.get("perks") if isinstance(obj, dict) else None
    if not isinstance(perks, dict):
        return set()
    return set([str(k) for k in perks.keys() if isinstance(k, str) and str(k)])


def _load_tech_ids(repo_root: Path) -> Set[str]:
    p = repo_root / "game" / "content" / "research" / "tech_v1.json"
    obj = _read_json(p)
    tech = obj.get("tech") if isinstance(obj, dict) else None
    if not isinstance(tech, dict):
        return set()
    return set([str(k) for k in tech.keys() if isinstance(k, str) and str(k)])


def export_dungeon_rewards_catalog_proof(*, work_root: Path) -> Dict[str, Any]:
    repo_root = Path(__file__).resolve().parents[1]
    scroll_keys = _load_spell_scroll_keys(repo_root)
    perk_ids = _load_perk_ids(repo_root)
    tech_ids = _load_tech_ids(repo_root)

    issues: List[Dict[str, Any]] = []
    reports_dir = work_root / "reports"

    report_files: List[Path] = []
    if reports_dir.is_dir():
        for p in sorted([pp for pp in reports_dir.iterdir() if pp.is_file()], key=lambda pp: pp.name):
            # Dungeon resolved reports are named dungeon_dungeon_<id>.json
            if p.name.startswith("dungeon_dungeon_") and p.name.endswith(".json"):
                report_files.append(p)

    validated_items = 0
    for p in report_files:
        obj = _read_json(p)
        if not isinstance(obj, dict):
            issues.append({"code": "invalid_json", "path": f"reports/{p.name}"})
            continue
        if str(obj.get("schema") or "") != "dungeon_report_v0":
            issues.append({"code": "schema_mismatch", "path": f"reports/{p.name}", "schema": str(obj.get("schema") or "")})
            continue
        items = obj.get("items")
        if not isinstance(items, list):
            issues.append({"code": "items_missing", "path": f"reports/{p.name}"})
            continue
        for idx, it in enumerate(items):
            if not isinstance(it, dict):
                issues.append({"code": "item_not_object", "path": f"reports/{p.name}", "idx": int(idx)})
                continue
            itype = str(it.get("type") or "")
            key = str(it.get("key") or "")
            if itype not in _ALLOWED_ITEM_TYPES:
                issues.append({"code": "item_type_unknown", "path": f"reports/{p.name}", "idx": int(idx), "type": itype})
                continue
            if itype == "scroll" and key not in scroll_keys:
                issues.append({"code": "scroll_key_unknown", "path": f"reports/{p.name}", "idx": int(idx), "key": key})
                continue
            if itype == "perk_token" and key not in perk_ids:
                issues.append({"code": "perk_id_unknown", "path": f"reports/{p.name}", "idx": int(idx), "key": key})
                continue
            if itype == "tech_note" and key not in tech_ids:
                issues.append({"code": "tech_id_unknown", "path": f"reports/{p.name}", "idx": int(idx), "key": key})
                continue
            validated_items += 1

    report = {
        "schema": "dungeon_rewards_catalog_proof_v1",
        "ok": len(issues) == 0,
        "issues": issues,
        "catalog": {
            "spells_scroll_keys": int(len(scroll_keys)),
            "perks": int(len(perk_ids)),
            "tech": int(len(tech_ids)),
        },
        "validated": {
            "dungeon_reports": int(len(report_files)),
            "items_checked": int(validated_items),
        },
    }

    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "dungeon_rewards_catalog_proof.json").write_text(canonical_dumps(report), encoding="utf-8")
    return report
