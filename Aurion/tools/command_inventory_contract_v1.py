"""Aurion Command Inventory Contract v1.

Purpose
-------
Extract all game command types defined in game/mvp/commands.py and verify
that each *core* command has at least one test referencing it.

Steps:
  1. Parse commands.py with regex to collect all `command_type == "..."` strings
  2. Scan tests/*.py for references to each extracted command type
  3. Write a structured inventory report

Core commands must appear in the test suite. Non-core commands are inventoried
but not gated.

Exit codes:
  0 — all core commands covered by tests
  1 — one or more core commands have no test coverage
  2 — exception during analysis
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

_COMMANDS_PY = ROOT / "game" / "mvp" / "commands.py"
_TESTS_DIR = ROOT / "tests"

# Core commands that MUST appear in the test suite.
CORE_COMMANDS: list[str] = [
    "REGISTER",
    "TRAVEL_START",
    "BATTLE_START",
    "DUNGEON_ENTER",
    "RESEARCH_START",
    "TRAIN",
    "BUILD_START",
    "VILLAGE_UPGRADE_START",
]

_COMMAND_TYPE_PATTERN = re.compile(r'command_type\s*==\s*"([A-Z_]+)"')
_COMMAND_SPEC_PATTERN = re.compile(r'"([A-Z_]+)"\s*:\s*CommandSpec\b')


def _extract_commands(commands_path: Path) -> list[str]:
    try:
        src = commands_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    found: set[str] = set()
    for m in _COMMAND_TYPE_PATTERN.finditer(src):
        found.add(m.group(1))
    for m in _COMMAND_SPEC_PATTERN.finditer(src):
        found.add(m.group(1))
    return sorted(found)


def _build_test_text_index(tests_dir: Path) -> str:
    parts: list[str] = []
    for f in sorted(tests_dir.glob("test_*.py")):
        try:
            parts.append(f.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            pass
    return "\n".join(parts)


def run_inventory(report_path: Path) -> dict[str, Any]:
    all_commands = _extract_commands(_COMMANDS_PY)
    test_corpus = _build_test_text_index(_TESTS_DIR)

    command_records: list[dict[str, Any]] = []
    uncovered_core: list[str] = []
    all_cmd_set = set(all_commands)

    for cmd in all_commands:
        covered = cmd in test_corpus
        is_core = cmd in CORE_COMMANDS
        if is_core and not covered:
            uncovered_core.append(cmd)
        command_records.append({
            "command": cmd,
            "core": is_core,
            "covered_by_tests": covered,
        })

    # Also check core commands not found via regex (e.g. handled via alias)
    for cmd in CORE_COMMANDS:
        if cmd not in all_cmd_set:
            covered = cmd in test_corpus
            if not covered:
                uncovered_core.append(cmd)
            command_records.append({
                "command": cmd,
                "core": True,
                "covered_by_tests": covered,
                "note": "not found via command_type== pattern",
            })

    covered_count = sum(1 for r in command_records if r["covered_by_tests"])

    doc: dict[str, Any] = {
        "schema": "command_inventory_contract_v1",
        "ok": len(uncovered_core) == 0,
        "total_commands": len(command_records),
        "covered_count": covered_count,
        "uncovered_core": sorted(set(uncovered_core)),
        "commands": command_records,
    }

    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Command Inventory Contract v1")
    parser.add_argument("--report", default=str(ROOT / "reports" / "command_inventory_contract_v1.json"))
    args = parser.parse_args(argv)

    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        doc = run_inventory(report_path)
        print(f"[CMD_INV] ok={doc['ok']}  total={doc['total_commands']}  covered={doc['covered_count']}")
        if doc["uncovered_core"]:
            print(f"[CMD_INV] UNCOVERED CORE: {doc['uncovered_core']}")
            return 1
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[CMD_INV] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
