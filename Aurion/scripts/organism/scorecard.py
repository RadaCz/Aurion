"""Aurion Organism Scorecard (ops-only).

This script produces a deterministic, static scorecard from the repository tree.
It does NOT execute network calls and it does NOT read external state.

Usage:
  python scripts/organism/scorecard.py
  python scripts/organism/scorecard.py --json

Scales:
  - Stars: 0..17 per layer
  - Percent: 0..100 per layer
"""

from __future__ import annotations

import argparse
import ast
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Tuple


@dataclass(frozen=True)
class LayerScore:
    name: str
    stars_17: int
    percent_100: int
    notes: List[str]


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _py_files_under(root: Path) -> List[Path]:
    if not root.exists():
        return []
    out: List[Path] = []
    for p in root.rglob("*.py"):
        if p.is_file():
            out.append(p)
    return sorted(out)


def _count_loc(files: Iterable[Path]) -> int:
    total = 0
    for p in files:
        try:
            total += len(p.read_text(encoding="utf-8").splitlines())
        except (OSError, UnicodeDecodeError):
            continue
    return total


class _ForbiddenVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.violations: List[str] = []

    def visit_Call(self, node: ast.Call) -> None:
        # Detect non-determinism sources used in locked truth.
        # NOTE: time.sleep is ops-only pacing; it is not treated as a truth violation here.
        fn = node.func
        name = ""
        if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name):
            name = f"{fn.value.id}.{fn.attr}"
        if name in {"uuid.uuid4", "time.time", "datetime.now", "datetime.utcnow"}:
            self.violations.append(name)
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        # Detect bare except
        if node.type is None:
            self.violations.append("bare_except")
        # Detect except Exception
        if isinstance(node.type, ast.Name) and node.type.id == "Exception":
            self.violations.append("except_Exception")
        self.generic_visit(node)


def _scan_forbidden_patterns(paths: List[Path]) -> Tuple[int, List[str]]:
    hits: List[str] = []
    for p in paths:
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
        except (OSError, UnicodeDecodeError, SyntaxError, ValueError):
            # SyntaxError is handled elsewhere by gate; keep scorecard stable.
            continue
        v = _ForbiddenVisitor()
        v.visit(tree)
        if v.violations:
            # Keep only unique patterns per file for stability.
            uniq = sorted(set(v.violations))
            hits.append(f"{p.as_posix()}: {','.join(uniq)}")
    return len(hits), hits


def _score_locked_layer(name: str, root: Path, required_paths: List[Path]) -> LayerScore:
    notes: List[str] = []
    files = _py_files_under(root)
    loc = _count_loc(files)
    missing = [str(p) for p in required_paths if not p.exists()]
    if missing:
        notes.append("missing_required: " + "; ".join(missing))
    violations_n, _hits = _scan_forbidden_patterns(files)
    if violations_n > 0:
        notes.append(f"forbidden_patterns_files={violations_n}")
    # Stars: start at 17, subtract for missing and violations.
    stars = 17
    if missing:
        stars = max(0, stars - min(6, len(missing)))
    if violations_n > 0:
        stars = max(0, stars - 10)
    # Percent: map stars to 0..100.
    percent = int(round((stars / 17.0) * 100))
    notes.append(f"py_files={len(files)}")
    notes.append(f"loc={loc}")
    return LayerScore(name=name, stars_17=stars, percent_100=percent, notes=notes)


def _score_autonomy(repo: Path) -> LayerScore:
    notes: List[str] = []
    roots = [repo / "aurion", repo / "scripts"]
    files: List[Path] = []
    for r in roots:
        files.extend(_py_files_under(r))
    files = sorted(set(files))
    loc = _count_loc(files)

    # Autonomy score is split:
    #  - structural completeness (entrypoints exist)
    #  - determinism boundaries (no forbidden patterns used for decisions)
    required = [
        repo / "aurion" / "tools" / "server_boot.py",
        repo / "aurion" / "tools" / "stack_supervisor.py",
        repo / "aurion" / "tools" / "backlog_loop_cli.py",
        repo / "aurion" / "tools" / "roadmap_seeder.py",
    ]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        notes.append("missing_required: " + "; ".join(missing))

    violations_n, _hits = _scan_forbidden_patterns(files)
    # In autonomy, time.sleep/time.time can be ops-only. We still score them as risk.
    stars = 17
    if missing:
        stars = max(0, stars - min(8, len(missing) * 2))
    if violations_n > 0:
        # Risk penalty, not a hard fail.
        stars = max(0, stars - min(10, 1 + (violations_n // 10)))
        notes.append(f"forbidden_pattern_risk_files={violations_n}")

    percent = int(round((stars / 17.0) * 100))
    notes.append(f"py_files={len(files)}")
    notes.append(f"loc={loc}")
    return LayerScore(name="AUTONOMY", stars_17=stars, percent_100=percent, notes=notes)


def build_scorecard(repo: Path) -> List[LayerScore]:
    core = _score_locked_layer(
        name="CORE",
        root=repo / "aurion_core",
        required_paths=[repo / "aurion_core" / "truth.py", repo / "aurion_core" / "canonical_json.py"],
    )
    studio = _score_locked_layer(
        name="STUDIO",
        root=repo / "studio",
        required_paths=[repo / "studio" / "bundle_verify.py"],
    )
    game = _score_locked_layer(
        name="GAME",
        root=repo / "game",
        required_paths=[repo / "game" / "mvp" / "product_exports_v1.py"],
    )
    autonomy = _score_autonomy(repo)
    return [core, studio, game, autonomy]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = ap.parse_args()

    repo = _repo_root()
    scores = build_scorecard(repo)

    if args.json:
        print(
            json.dumps(
                {
                    "schema": "aurion_scorecard_v1",
                    "layers": [
                        {
                            "name": s.name,
                            "stars_17": int(s.stars_17),
                            "percent_100": int(s.percent_100),
                            "notes": list(s.notes),
                        }
                        for s in scores
                    ],
                },
                sort_keys=True,
                separators=(",", ":"),
            )
        )
        return 0

    # Human-readable
    print("AURION SCORECARD (0..17 stars)")
    for s in scores:
        stars = "*" * int(s.stars_17)
        print(f"- {s.name}: {s.stars_17}/17  ({s.percent_100}%)  {stars}")
        for n in s.notes:
            print(f"    - {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
