"""Aurion Test Quality Matrix v1.

Purpose
-------
Scan the tests/ directory, categorize every test file by product area,
count tests per area, and emit a structured quality-matrix report.

Categories are derived from the test file name prefix:
  test_battle_*     → battle
  test_village_*    → village
  test_travel_*     → travel
  test_alliance_*   → alliance
  test_dungeon_*    → dungeon
  test_ui_*         → ui
  test_ops_*        → ops
  test_core_*       → core
  test_web_ui_*     → web_ui
  test_studio_*     → studio
  test_portal_*     → portal
  test_player_*     → player
  test_world_*      → world
  test_economy_*    → economy
  test_season_*     → season
  test_market_*     → market
  test_game_*       → game
  test_unified_*    → unified
  (anything else)   → other

Also counts:
- Total test files
- Total test functions (def test_*)
- Files with at least one pytest.mark.slow_io / pytest.mark.api mark

Exit codes:
  0 — report written successfully
  2 — exception during scan
"""

from __future__ import annotations

import argparse
import ast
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

_CATEGORY_PREFIXES: list[tuple[str, str]] = [
    ("test_battle_", "battle"),
    ("test_village_", "village"),
    ("test_travel_", "travel"),
    ("test_alliance_", "alliance"),
    ("test_dungeon_", "dungeon"),
    ("test_web_ui_", "web_ui"),
    ("test_ui_", "ui"),
    ("test_ops_", "ops"),
    ("test_core_", "core"),
    ("test_studio_", "studio"),
    ("test_portal_", "portal"),
    ("test_player_", "player"),
    ("test_world_", "world"),
    ("test_economy_", "economy"),
    ("test_season_", "season"),
    ("test_market_", "market"),
    ("test_unified_", "unified"),
    ("test_game_", "game"),
]


def _categorize(filename: str) -> str:
    for prefix, cat in _CATEGORY_PREFIXES:
        if filename.startswith(prefix):
            return cat
    return "other"


def _count_test_fns(src: str) -> int:
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return 0
    return sum(
        1 for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    )


def _has_slow_or_api_mark(src: str) -> bool:
    return bool(re.search(r"pytest\.mark\.(slow_io|api)\b", src))


def run_matrix(report_path: Path) -> dict[str, Any]:
    category_stats: dict[str, dict[str, Any]] = {}
    total_files = 0
    total_fns = 0

    for f in sorted(_TESTS_DIR.glob("test_*.py")):
        total_files += 1
        name = f.name
        cat = _categorize(name)
        try:
            src = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            src = ""

        fn_count = _count_test_fns(src)
        slow = _has_slow_or_api_mark(src)
        total_fns += fn_count

        if cat not in category_stats:
            category_stats[cat] = {"category": cat, "files": 0, "test_functions": 0, "has_io_tests": False}
        category_stats[cat]["files"] += 1
        category_stats[cat]["test_functions"] += fn_count
        if slow:
            category_stats[cat]["has_io_tests"] = True

    categories = sorted(category_stats.values(), key=lambda r: -r["test_functions"])

    doc: dict[str, Any] = {
        "schema": "test_quality_matrix_v1",
        "ok": True,
        "total_files": total_files,
        "total_test_functions": total_fns,
        "category_count": len(categories),
        "categories": categories,
    }

    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Test Quality Matrix v1")
    parser.add_argument("--report", default=str(ROOT / "reports" / "test_quality_matrix_v1.json"))
    args = parser.parse_args(argv)

    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        doc = run_matrix(report_path)
        print(f"[QUALITY_MATRIX] files={doc['total_files']}  fns={doc['total_test_functions']}  cats={doc['category_count']}")
        for row in doc["categories"]:
            print(f"  {row['category']:20s}  files={row['files']:3d}  fns={row['test_functions']:4d}")
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[QUALITY_MATRIX] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
