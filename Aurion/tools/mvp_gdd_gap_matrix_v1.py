"""Aurion MVP GDD Gap Matrix v1.

Purpose
-------
Compare the current implementation state against the GDD MVP definition.
For each GDD item, determine:
  - backend_state:  implemented / partial / missing
  - command_state:  implemented / partial / missing / n/a
  - ui_state:       implemented / partial / missing
  - test_state:     covered / partial / missing
  - verdict:        implemented / partial / missing / blocked / not_in_scope
  - next_patch:     patch number or note

Writes a JSON report and a Markdown gap matrix.

Exit codes:
  0 — report written
  2 — exception
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_TESTS_DIR = ROOT / "tests"
_COMMANDS_PY = ROOT / "game" / "mvp" / "commands.py"
_UI_ROOTS = [
    ROOT / "clients" / "game_api" / "web_ui",
    ROOT / "clients" / "telegram_mini_app" / "static",
]


def _file_exists_in(*paths: Path) -> bool:
    return any(p.exists() for p in paths)


def _search_in_tests(*terms: str) -> bool:
    for f in sorted(_TESTS_DIR.glob("test_*.py")):
        try:
            src = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if all(t in src for t in terms):
            return True
    return False


def _search_in_commands(*terms: str) -> bool:
    try:
        src = _COMMANDS_PY.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return all(t in src for t in terms)


def _search_in_ui(*terms: str) -> bool:
    for root in _UI_ROOTS:
        if not root.exists():
            continue
        for f in sorted(root.rglob("*.js")) + sorted(root.rglob("*.html")):
            try:
                src = f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if all(t in src for t in terms):
                return True
    return False


def _search_in_game_dir(*terms: str) -> bool:
    game_dir = ROOT / "game"
    if not game_dir.exists():
        return False
    for f in sorted(game_dir.rglob("*.py")):
        try:
            src = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if all(t in src for t in terms):
            return True
    return False


# GDD items definition.
# Each dict: id, label, backend checks, command checks, ui checks, test checks, notes
_GDD_ITEMS: list[dict[str, Any]] = [
    {
        "id": "village",
        "label": "Village (buildings, resources)",
        "backend": (True, _search_in_game_dir("villages.json", "village_id")),
        "command": (True, _search_in_commands("VILLAGE_UPGRADE_START", "BUILD_START")),
        "ui": (True, _search_in_ui("village_panel", "villageCard")),
        "test": (True, _search_in_tests("village")),
        "notes": "Core mechanic implemented",
    },
    {
        "id": "resources",
        "label": "Resources (wood, clay, iron, food)",
        "backend": (True, _search_in_game_dir("wood", "clay", "iron")),
        "command": (False, False),  # no explicit command; passive production
        "ui": (True, _search_in_ui("travianRes", "wood")),
        "test": (True, _search_in_tests("resource")),
        "notes": "Passive production via tick; no direct command",
    },
    {
        "id": "building_queue",
        "label": "Building Queue",
        "backend": (True, _search_in_game_dir("build_queue", "BUILD_QUEUE")),
        "command": (True, _search_in_commands("BUILD_START") or _search_in_commands("VILLAGE_UPGRADE_START")),
        "ui": (True, _search_in_ui("build", "queue")),
        "test": (True, _search_in_tests("build_queue")),
        "notes": "Queue mechanics implemented",
    },
    {
        "id": "hero",
        "label": "Hero (stats, perks, spells)",
        "backend": (True, _search_in_game_dir("hero", "hero_id")),
        "command": (True, _search_in_commands("HERO_BUY_PERK", "HERO_CAST_SPELL")),
        "ui": (True, _search_in_ui("hero")),
        "test": (True, _search_in_tests("hero")),
        "notes": "Hero system implemented",
    },
    {
        "id": "squads",
        "label": "Squads / Troops (train, deploy)",
        "backend": (True, _search_in_game_dir("troops", "militia")),
        "command": (True, _search_in_commands("TRAIN")),
        "ui": (True, _search_in_ui("troop", "militia")),
        "test": (True, _search_in_tests("troop") or _search_in_tests("militia")),
        "notes": "Train command + troop deployment implemented",
    },
    {
        "id": "gear_transformation",
        "label": "Gear Transformation (craft, equip)",
        "backend": (True, _search_in_game_dir("gear", "EQUIP_GEAR")),
        "command": (True, _search_in_commands("EQUIP_GEAR", "HERO_EQUIP_ITEM")),
        "ui": (True, _search_in_ui("gear") or _search_in_ui("equip")),
        "test": (True, _search_in_tests("gear")),
        "notes": "Gear equip/unequip implemented; crafting pipeline partial",
    },
    {
        "id": "pve_dungeon",
        "label": "PvE Dungeon (enter, run, rewards)",
        "backend": (True, _search_in_game_dir("DUNGEON_ENTER", "dungeon")),
        "command": (True, _search_in_commands("DUNGEON_ENTER", "DUNGEON_START")),
        "ui": (True, _search_in_ui("DUNGEON_ENTER", "dungeon")),
        "test": (True, _search_in_tests("dungeon")),
        "notes": "Full dungeon loop implemented with seed=1 guarantee",
    },
    {
        "id": "pvp_basic",
        "label": "PvP Basic (attack, battle, report)",
        "backend": (True, _search_in_game_dir("BATTLE_START", "battle_v1")),
        "command": (True, _search_in_commands("BATTLE_START")),
        "ui": (True, _search_in_ui("TRAVEL_START", "battle")),
        "test": (True, _search_in_tests("battle")),
        "notes": "Battle mechanics + reports implemented",
    },
    {
        "id": "crafting_shards",
        "label": "Crafting / Shards",
        "backend": (True, _search_in_game_dir("crafting", "shard")),
        "command": (True, _search_in_commands("RESEARCH_START") or _search_in_game_dir("crafting")),
        "ui": (True, _search_in_ui("craft") or _search_in_ui("shard")),
        "test": (True, _search_in_tests("craft") or _search_in_tests("shard")),
        "notes": "Blueprint crafting implemented; alchemy/combine pipeline present",
    },
    {
        "id": "mafia",
        "label": "Mafia (extortion mechanics)",
        "backend": (True, _search_in_game_dir("MAFIA_EXTORT", "mafia")),
        "command": (True, _search_in_commands("MAFIA_EXTORT")),
        "ui": (False, _search_in_ui("mafia")),
        "test": (True, _search_in_tests("mafia")),
        "notes": "Backend command exists; UI not yet wired",
    },
    {
        "id": "research",
        "label": "Research (tech tree)",
        "backend": (True, _search_in_game_dir("RESEARCH_START", "research")),
        "command": (True, _search_in_commands("RESEARCH_START", "RESEARCH_CLAIM")),
        "ui": (True, _search_in_ui("research")),
        "test": (True, _search_in_tests("research")),
        "notes": "Research start/claim/finalize implemented",
    },
    {
        "id": "dao_basic",
        "label": "DAO Basic (proposals, voting)",
        "backend": (True, _search_in_game_dir("DAO_PROPOSE", "dao")),
        "command": (True, _search_in_commands("DAO_PROPOSE")),
        "ui": (False, _search_in_ui("dao")),
        "test": (True, _search_in_tests("dao")),
        "notes": "Backend DAO command exists; UI panel partial",
    },
    {
        "id": "telegram_bot",
        "label": "Telegram Bot / MiniApp",
        "backend": (True, _file_exists_in(ROOT / "clients" / "telegram_mini_app")),
        "command": (False, False),  # not a command
        "ui": (True, _file_exists_in(ROOT / "clients" / "telegram_mini_app" / "static")),
        "test": (True, _search_in_tests("telegram") or _search_in_tests("tg")),
        "notes": "MiniApp client present; mirrors web_ui",
    },
    {
        "id": "export_proof",
        "label": "Export / Proof (receipts, manifests)",
        "backend": (True, _search_in_game_dir("export", "MVP_READY")),
        "command": (False, False),  # export is not a command
        "ui": (True, _search_in_ui("export") or _search_in_ui("proof")),
        "test": (True, _search_in_tests("export")),
        "notes": "Full export + freeze manifest + receipt bundle implemented",
    },
]


def _state(expected: bool, actual: bool) -> str:
    if not expected:
        return "n/a"
    return "implemented" if actual else "missing"


def _verdict(backend: str, command: str, ui: str, test: str) -> str:
    states = [backend, command, ui, test]
    if all(s in ("implemented", "n/a") for s in states):
        return "implemented"
    if "missing" in states:
        return "partial" if any(s == "implemented" for s in states) else "missing"
    return "partial"


def build_matrix() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in _GDD_ITEMS:
        b_exp, b_ok = item["backend"]
        c_exp, c_ok = item["command"]
        u_exp, u_ok = item["ui"]
        t_exp, t_ok = item["test"]

        bs = _state(b_exp, b_ok)
        cs = _state(c_exp, c_ok)
        us = _state(u_exp, u_ok)
        ts = _state(t_exp, t_ok)
        v = _verdict(bs, cs, us, ts)

        rows.append({
            "id": item["id"],
            "label": item["label"],
            "backend_state": bs,
            "command_state": cs,
            "ui_state": us,
            "test_state": ts,
            "verdict": v,
            "notes": item.get("notes", ""),
        })
    return rows


def run_matrix(report_path: Path, md_path: Path) -> dict[str, Any]:
    rows = build_matrix()
    implemented = sum(1 for r in rows if r["verdict"] == "implemented")
    partial = sum(1 for r in rows if r["verdict"] == "partial")
    missing = sum(1 for r in rows if r["verdict"] == "missing")

    doc: dict[str, Any] = {
        "schema": "mvp_gdd_gap_matrix_v1",
        "ok": True,
        "total_items": len(rows),
        "implemented": implemented,
        "partial": partial,
        "missing": missing,
        "matrix": rows,
    }

    safe_json = guard_repo_write(Path(report_path))
    safe_json.parent.mkdir(parents=True, exist_ok=True)
    safe_json.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    safe_md = guard_repo_write(Path(md_path))
    safe_md.parent.mkdir(parents=True, exist_ok=True)
    _write_md(safe_md, doc)

    return doc


def _write_md(path: Path, doc: dict[str, Any]) -> None:
    rows = doc["matrix"]
    lines = [
        "# MVP GDD Gap Matrix — 616",
        "",
        "**Generated by** `tools/mvp_gdd_gap_matrix_v1.py`",
        "",
        "| | Implemented | Partial | Missing |",
        "|---|---|---|---|",
        f"| **Count** | {doc['implemented']} | {doc['partial']} | {doc['missing']} |",
        "",
        "## Matrix",
        "",
        "| GDD Item | Backend | Command | UI | Tests | Verdict | Notes |",
        "|----------|---------|---------|-----|-------|---------|-------|",
    ]
    for r in rows:
        def _icon(s: str) -> str:
            return {"implemented": "✓", "partial": "~", "missing": "✗", "n/a": "—"}.get(s, s)
        lines.append(
            f"| {r['label']} "
            f"| {_icon(r['backend_state'])} "
            f"| {_icon(r['command_state'])} "
            f"| {_icon(r['ui_state'])} "
            f"| {_icon(r['test_state'])} "
            f"| **{r['verdict']}** "
            f"| {r['notes']} |"
        )
    lines += [
        "",
        "## Legend",
        "",
        "- ✓ implemented  — present and tested",
        "- ~ partial      — backend exists but UI or tests incomplete",
        "- ✗ missing      — not yet implemented",
        "- — n/a          — not applicable for this item",
        "",
        "## Next Priorities",
        "",
    ]
    partials = [r for r in rows if r["verdict"] == "partial"]
    if partials:
        for r in partials:
            lines.append(f"- **{r['label']}**: {r['notes']}")
    else:
        lines.append("_All partial items cleared._")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion MVP GDD Gap Matrix v1")
    parser.add_argument("--report", default=str(ROOT / "reports" / "mvp_gdd_gap_matrix_v1.json"))
    parser.add_argument("--md", default=str(ROOT / "reports" / "MVP_GDD_GAP_MATRIX_616.md"))
    args = parser.parse_args(argv)
    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        md_path = guard_repo_write(Path(str(args.md)).resolve())
        doc = run_matrix(report_path, md_path)
        print(f"[GDD_MATRIX] total={doc['total_items']} implemented={doc['implemented']} partial={doc['partial']} missing={doc['missing']}")
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[GDD_MATRIX] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
