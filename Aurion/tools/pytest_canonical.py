"""Deterministic canonical pytest runner.

Runs tests in a stable, explicit order:
  1) Core
  2) Studio
  3) Shared/infra (everything else that is not game)
  4) Game (largest)

Design goals:
- Stable ordering across platforms (sorted paths)
- No reliance on filesystem enumeration order
- No wall-clock or randomness
- Windows-safe: relative paths + batched invocations (avoids command-line length limits)

Usage:
  python tools/pytest_canonical.py -- <extra pytest args>

Notes:
- Uses file ordering supplied on CLI; pytest preserves that ordering.
- Default root is the repository root (parent of this file).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Iterable, List, Tuple

DEFAULT_BATCH_SIZE = 100


def _discover_tests(tests_dir: Path) -> List[Path]:
    return sorted((p for p in tests_dir.rglob("test_*.py") if p.is_file()), key=lambda p: str(p.as_posix()))


def _classify_test_file(p: Path) -> str:
    """Return one of: core, studio, game, other."""
    name = p.name.lower()

    if name.startswith("test_core"):
        return "core"
    if "_core" in name or name.endswith("_core.py"):
        return "core"

    if "studio" in name and "game" not in name:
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
    if name.startswith("test_game"):
        return "game"
    for t in game_tokens:
        if t in name:
            return "game"

    return "other"


def _plan(files: Iterable[Path]) -> Tuple[List[Path], List[Path], List[Path], List[Path]]:
    core: List[Path] = []
    studio: List[Path] = []
    other: List[Path] = []
    game: List[Path] = []

    for p in files:
        group = _classify_test_file(p)
        if group == "core":
            core.append(p)
        elif group == "studio":
            studio.append(p)
        elif group == "game":
            game.append(p)
        else:
            other.append(p)

    core = sorted(core, key=lambda p: str(p.as_posix()))
    studio = sorted(studio, key=lambda p: str(p.as_posix()))
    other = sorted(other, key=lambda p: str(p.as_posix()))
    game = sorted(game, key=lambda p: str(p.as_posix()))

    return core, studio, other, game


def _rel(repo_root: Path, p: Path) -> str:
    return str(p.relative_to(repo_root)).replace("\\", "/")


def _batch(items: List[str], size: int) -> List[List[str]]:
    n = max(1, int(size))
    return [items[i : i + n] for i in range(0, len(items), n)]


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument(
        "--mode",
        default="canonical",
        choices=["canonical", "core", "studio", "fast"],
        help=(
            "Which test set to run. canonical=core+studio+other+game, "
            "core=core only, studio=studio only, fast=core+studio+other (skip game)."
        ),
    )
    parser.add_argument(
        "--tests-dir",
        default="tests",
        help="Tests directory relative to repo root (default: tests)",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help="Max test files per pytest invocation (default: 100)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the planned file order and exit.",
    )
    parser.add_argument(
        "--strict-groups",
        action="store_true",
        help=(
            "Fail if any test file falls into the 'other' bucket. "
            "Use this to enforce naming migration toward test_core_*, test_studio_*, test_game_* only."
        ),
    )
    parser.add_argument(
        "pytest_args",
        nargs=argparse.REMAINDER,
        help="Extra args passed to pytest. Use '--' before args.",
    )

    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]
    tests_dir = (repo_root / args.tests_dir).resolve()
    if not tests_dir.exists() or not tests_dir.is_dir():
        raise FileNotFoundError(f"tests dir not found: {tests_dir}")

    files = _discover_tests(tests_dir)
    core, studio, other, game = _plan(files)

    if args.strict_groups and len(other) > 0:
        print("PYTEST PLAN ERROR: strict groups enabled but some tests are ungrouped ('other')", file=sys.stderr)
        for p in sorted(other, key=lambda q: str(q.as_posix())):
            print(_rel(repo_root, p), file=sys.stderr)
        return 2

    if args.mode == "core":
        planned = core
    elif args.mode == "studio":
        planned = studio
    elif args.mode == "fast":
        planned = core + studio + other
    else:
        planned = core + studio + other + game

    print("." * 72)
    print(
        f"PYTEST PLAN: mode={args.mode} core={len(core)} studio={len(studio)} other={len(other)} game={len(game)} "
        f"total={len(planned)} batches={len(_batch([_rel(repo_root, p) for p in planned], args.batch_size))}"
    )
    if len(core) > 0:
        print(f"CORE   first: {_rel(repo_root, core[0])}")
    if len(studio) > 0:
        print(f"STUDIO first: {_rel(repo_root, studio[0])}")
    if len(other) > 0:
        print(f"OTHER  first: {_rel(repo_root, other[0])}")
    if len(game) > 0:
        print(f"GAME   first: {_rel(repo_root, game[0])}")
    print("." * 72)

    if args.dry_run:
        for p in planned:
            print(_rel(repo_root, p))
        return 0

    passthrough = list(args.pytest_args)
    if len(passthrough) > 0 and passthrough[0] == "--":
        passthrough = passthrough[1:]

    rel_files = [_rel(repo_root, p) for p in planned]
    batches = _batch(rel_files, args.batch_size)
    total_passed = 0
    total_failed = 0
    total_skipped = 0

    for idx, chunk in enumerate(batches, start=1):
        cmd: List[str] = [sys.executable, "-m", "pytest", *passthrough, *chunk]
        print(f"PYTEST BATCH {idx}/{len(batches)}: {len(chunk)} files", flush=True)
        completed = subprocess.run(cmd, cwd=str(repo_root))
        if completed.returncode != 0:
            print(
                f"PYTEST CANONICAL FAILED: batch {idx}/{len(batches)} exit={completed.returncode}",
                file=sys.stderr,
            )
            print(
                f"PYTEST CANONICAL SUMMARY: planned={len(planned)} batches_done={idx - 1} "
                f"batches_total={len(batches)} (stopped on first failure)",
                file=sys.stderr,
            )
            return int(completed.returncode)

    print(
        f"PYTEST CANONICAL PASS: files={len(planned)} batches={len(batches)} "
        f"(pytest exit summaries above per batch)"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except FileNotFoundError as e:
        print(str(e), file=sys.stderr)
        raise SystemExit(2)
