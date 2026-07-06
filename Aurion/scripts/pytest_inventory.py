"""Pytest inventory helper.

Purpose
-------
Give the project a *human-readable* and *machine-readable* view of the test suite
without importing test modules.

This is intentionally a best-effort static scan. It never fails the build; it
only reports.

Outputs
-------
- stdout: canonical JSON report
- exit code: 0

Example
-------
    python scripts/pytest_inventory.py --out docs/_generated/test_inventory.json
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class _TestFileInfo:
    path: str
    markers: list[str]


def _iter_test_files(repo_root: Path) -> Iterable[Path]:
    tests_dir = repo_root / "tests"
    if not tests_dir.exists():
        return []
    return sorted(tests_dir.glob("test_*.py"), key=lambda p: p.as_posix())


def _extract_markers(text: str) -> list[str]:
    # Very small, explicit marker detector.
    # We deliberately avoid regex complexity; deterministic string scan only.
    markers: set[str] = set()
    for line in text.splitlines():
        s = (line or "").strip()
        if not s.startswith("@pytest.mark."):
            continue
        # Format: @pytest.mark.NAME or @pytest.mark.NAME(...)
        tail = s[len("@pytest.mark.") :]
        name = tail.split("(", 1)[0].strip()
        if name:
            markers.add(name)
    return sorted(markers)


def _build_report(repo_root: Path) -> dict:
    files: list[_TestFileInfo] = []
    marker_counts: dict[str, int] = {}
    unmarked: list[str] = []

    for p in _iter_test_files(repo_root):
        text = p.read_text(encoding="utf-8", errors="replace")
        markers = _extract_markers(text)
        files.append(_TestFileInfo(path=str(p.relative_to(repo_root)).replace("\\", "/"), markers=markers))
        if not markers:
            unmarked.append(files[-1].path)
        for m in markers:
            marker_counts[m] = int(marker_counts.get(m, 0)) + 1

    report = {
        "schema": "pytest_inventory_v1",
        "counts": {
            "test_files_total": len(files),
            "test_files_unmarked": len(unmarked),
            "markers_total": len(marker_counts),
        },
        "marker_counts": {k: marker_counts[k] for k in sorted(marker_counts)},
        "unmarked_files": unmarked,
        "files": [{"path": f.path, "markers": f.markers} for f in files],
    }
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="", help="Optional output JSON path")
    args = ap.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    report = _build_report(repo_root)
    out = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2)
    print(out)

    if args.out:
        dst = (repo_root / args.out).resolve() if not Path(args.out).is_absolute() else Path(args.out)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(out + "\n", encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
