"""Tests inventory / audit tool.

Purpose:
- Provide a deterministic, canonical view of the test suite structure.
- Help migration toward clear naming (test_core_*, test_studio_*, test_game_*).

This tool is read-only: it does not modify any files.

Usage:
  python tools/tests_inventory.py
  python tools/tests_inventory.py --json
  python tools/tests_inventory.py --check

--check rules (fails with exit code 2):
- No duplicate basenames across tests/ (collisions hurt readability).
- No AURION_BUILD_V*.txt present in repo root.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple


def _discover(tests_dir: Path) -> List[Path]:
    # Deterministic ordering regardless of filesystem.
    # Keep the rglob wrapped by sorted(...) on the same line: our determinism
    # mines scanner enforces this as a hard rule.
    return sorted((p for p in tests_dir.rglob("test_*.py") if p.is_file()), key=lambda p: str(p.as_posix()))


def _classify(name: str) -> str:
    n = name.lower()
    if n.startswith("test_core") or "_core" in n or n.endswith("_core.py"):
        return "core"
    if "studio" in n and "game" not in n:
        return "studio"

    game_tokens = (
        "game_",
        "dungeon",
        "battle",
        "expedition",
        "quest",
        "season",
        "village",
        "npc",
        "pvp",
        "pve",
        "scan_",
        "fog_",
        "salvage",
        "craft",
        "hero",
        "war",
        "market",
        "alliance",
        "telegram",
        "weekly",
        "daily",
    )
    if n.startswith("test_game") or any(t in n for t in game_tokens):
        return "game"
    return "other"


def _root_has_build_notes(repo_root: Path) -> List[Path]:
    return sorted(repo_root.glob("AURION_BUILD_V*.txt"), key=lambda p: str(p.as_posix()))


def _check_no_duplicate_basenames(files: List[Path]) -> Tuple[bool, List[str]]:
    seen: Dict[str, Path] = {}
    problems: List[str] = []
    ok = True
    for p in files:
        b = p.name
        if b in seen:
            ok = False
            problems.append(f"duplicate test filename: {b} (at {seen[b]} and {p})")
        else:
            seen[b] = p
    return ok, problems


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("--tests-dir", default="tests")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    parser.add_argument("--check", action="store_true", help="Run audit checks")
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]
    tests_dir = (repo_root / args.tests_dir).resolve()
    if not tests_dir.exists() or not tests_dir.is_dir():
        print(f"tests dir not found: {tests_dir}", file=sys.stderr)
        return 2

    files = _discover(tests_dir)
    groups: Dict[str, List[str]] = {"core": [], "studio": [], "other": [], "game": []}
    for p in files:
        g = _classify(p.name)
        rel = str(p.relative_to(repo_root)).replace("\\", "/")
        groups[g].append(rel)

    root_build_notes = [str(p.name) for p in _root_has_build_notes(repo_root)]

    payload = {
        "counts": {k: len(v) for k, v in groups.items()},
        "root_build_notes": root_build_notes,
        "groups": groups,
    }

    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False))
    else:
        print("." * 72)
        c = payload["counts"]
        print(f"TEST INVENTORY: core={c['core']} studio={c['studio']} other={c['other']} game={c['game']}")
        if len(root_build_notes) > 0:
            print(f"ROOT BUILD NOTES (forbidden): {', '.join(root_build_notes)}")
        print("." * 72)

    if args.check:
        ok = True

        ok_names, probs = _check_no_duplicate_basenames(files)
        if not ok_names:
            ok = False
            for p in probs:
                print(p, file=sys.stderr)

        if len(root_build_notes) > 0:
            ok = False
            for n in root_build_notes:
                print(f"forbidden file in repo root: {n}", file=sys.stderr)

        return 0 if ok else 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
