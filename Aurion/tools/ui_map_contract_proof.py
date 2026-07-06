from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Set

from aurion_core.canonical_json import canonical_dumps


_ALLOWED_TOP_LEVEL_KEYS: Set[str] = {
    # envelope
    "ok",
    "schema",
    "reason",
    "human_hint",
    # world context
    "tick",
    # tile context
    "tile_xy",
    "tile",
    "poi",
    "seen",
    "scanned",
    # player context
    "player_id",
    "player_xy",
    "travel",
    # village preview
    "village_id",
    "village_state_hint",
    # expedition context
    "expedition",
    "expedition_node",
    "expedition_result",
    "dungeon",
    "dungeon_result",
    # UI suggestions
    "actions",
    "notes",
}


def _extract_ui_tile_info_section(js: str) -> str:
    # Only analyze the tile-info panel function which consumes /api/game/map/tile_explain.
    m = re.search(r"window\.__ui_map_showTileInfo\s*=\s*async\s*function\s+showTileInfo\([^)]*\)\s*\{", js)
    if not m:
        return ""
    start = m.start()
    # Find the next top-level `window.__ui_map_` assignment after this function.
    m2 = re.search(r"\n\s*window\.__ui_map_[A-Za-z0-9_]+\s*=", js[m.end() :])
    if not m2:
        return js[start:]
    end = m.end() + m2.start()
    return js[start:end]


def _extract_data_keys(js_section: str) -> Set[str]:
    keys: Set[str] = set()
    for m in re.finditer(r"\bdata\.([A-Za-z_][A-Za-z0-9_]*)\b", js_section):
        keys.add(m.group(1))
    return keys


def export_ui_map_contract_proof(*, repo_root: Path, work_root: Path) -> None:
    report: Dict[str, Any] = {
        "schema": "ui_map_contract_proof_v1",
        "ok": True,
        "violations_total": 0,
        "violations": [],
        "allowed_keys": sorted(_ALLOWED_TOP_LEVEL_KEYS),
        "variants": [],
        "used_keys_union": [],
    }

    violations: List[Dict[str, Any]] = []

    js_paths = [
        ("web", repo_root / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_map.js"),
        ("telegram", repo_root / "clients" / "telegram_mini_app" / "static" / "ui" / "modules" / "ui_map.js"),
    ]

    used_by_variant: Dict[str, Set[str]] = {}

    for variant, p in js_paths:
        if not p.exists():
            violations.append({"code": "missing_ui_file", "variant": variant, "path": str(p)})
            continue
        try:
            full = p.read_text(encoding="utf-8")
            sect = _extract_ui_tile_info_section(full)
            if not sect:
                violations.append({"code": "tile_explain_consumer_not_found", "variant": variant, "path": str(p)})
                continue
            keys = _extract_data_keys(sect)
            used_by_variant[variant] = set(keys)
            report["variants"].append({"variant": variant, "path": str(p), "used_keys": sorted(keys)})
        except (OSError, ValueError, UnicodeDecodeError) as e:
            violations.append({"code": "ui_read_failed", "variant": variant, "path": str(p), "detail": str(e)})

    # Allowlist enforcement (union)
    used_union: Set[str] = set()
    for s in used_by_variant.values():
        used_union |= set(s)

    for k in sorted(used_union):
        if k not in _ALLOWED_TOP_LEVEL_KEYS:
            violations.append({"code": "unknown_response_key", "key": str(k)})

    # Parity enforcement: web and telegram must consume identical response keys.
    if "web" in used_by_variant and "telegram" in used_by_variant:
        web_keys = set(used_by_variant["web"])
        tg_keys = set(used_by_variant["telegram"])
        only_web = sorted(list(web_keys - tg_keys))
        only_tg = sorted(list(tg_keys - web_keys))
        if only_web or only_tg:
            violations.append({
                "code": "variant_drift",
                "only_web": only_web,
                "only_telegram": only_tg,
            })

    report["used_keys_union"] = sorted(used_union)
    report["violations"] = violations
    report["violations_total"] = int(len(violations))
    report["ok"] = bool(len(violations) == 0)

    out_dir = Path(str(work_root)) / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "ui_map_contract_proof.json"
    out_path.write_text(canonical_dumps(report) + "\n", encoding="utf-8")


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--work-root", required=True)
    args = ap.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    export_ui_map_contract_proof(repo_root=repo_root, work_root=Path(str(args.work_root)))
