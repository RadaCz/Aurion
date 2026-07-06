#!/usr/bin/env python3
"""
Generate a deterministic report from tests/TEST_MANIFEST.json.

Outputs:
- reports/test_manifest_report.md
- reports/test_manifest_report.json

This tool is intentionally deterministic:
- sorted ordering everywhere
- canonical JSON output
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json


@dataclass(frozen=True)
class TestRec:
    file: str
    function: str
    loc: int
    asserts: int
    raises: int
    snapshot_like: bool
    category: str
    docstring: str


def _load_manifest(manifest_path: Path) -> dict:
    try:
        raw = manifest_path.read_text(encoding="utf-8")
    except FileNotFoundError as e:
        raise FileNotFoundError(f"Missing manifest: {manifest_path}") from e
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON in manifest: {manifest_path}") from e


def _iter_tests(manifest: dict) -> list[TestRec]:
    out: list[TestRec] = []
    files = manifest.get("files") or []
    for f in files:
        file_path = str(f.get("file") or "")
        for t in (f.get("tests") or []):
            out.append(
                TestRec(
                    file=file_path,
                    function=str(t.get("function") or ""),
                    loc=int(t.get("loc") or 0),
                    asserts=int(t.get("asserts") or 0),
                    raises=int(t.get("raises") or 0),
                    snapshot_like=bool(t.get("snapshot_like")),
                    category=str(t.get("category") or ""),
                    docstring=str(t.get("docstring") or ""),
                )
            )
    out.sort(key=lambda r: (r.file, r.function))
    return out


def _category_counts(tests: list[TestRec]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for t in tests:
        counts[t.category] = counts.get(t.category, 0) + 1
    return {k: counts[k] for k in sorted(counts.keys())}


def _write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")


def _write_md(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _md_table(rows: list[TestRec], limit: int) -> str:
    cols = ["file", "function", "loc", "asserts", "raises", "snapshot_like", "category"]
    lines = []
    lines.append("| " + " | ".join(cols) + " |")
    lines.append("|" + "|".join(["---"] * len(cols)) + "|")
    for r in rows[:limit]:
        lines.append(
            "| "
            + " | ".join(
                [
                    r.file,
                    r.function,
                    str(r.loc),
                    str(r.asserts),
                    str(r.raises),
                    "true" if r.snapshot_like else "false",
                    r.category,
                ]
            )
            + " |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    manifest_path = repo_root / "tests" / "TEST_MANIFEST.json"
    manifest = _load_manifest(manifest_path)
    tests = _iter_tests(manifest)

    total_files = int((manifest.get("stats") or {}).get("files") or 0)
    total_tests = len(tests)

    cat_counts = _category_counts(tests)
    snapshot_like = [t for t in tests if t.snapshot_like]
    low_assert_no_raises = [t for t in tests if t.asserts <= 1 and t.raises == 0]
    long_tests = [t for t in tests if t.loc >= 200]
    implicit = [t for t in tests if t.asserts == 0 and t.raises == 0]

    # Sort heavy lists deterministically
    longest = sorted(tests, key=lambda t: (-t.loc, t.file, t.function))
    snap_low = sorted(
        [t for t in tests if t.snapshot_like and t.asserts <= 1 and t.raises == 0],
        key=lambda t: (-t.loc, t.file, t.function),
    )
    implicit_sorted = sorted(implicit, key=lambda t: (-t.loc, t.file, t.function))

    md_lines = []
    md_lines.append("# Aurion Test Suite Report (from TEST_MANIFEST.json)\n")
    md_lines.append("Generated from `tests/TEST_MANIFEST.json`.\n\n")
    md_lines.append(f"- Files: **{total_files}**\n")
    md_lines.append(f"- Tests: **{total_tests}**\n\n")

    md_lines.append("## Category distribution (heuristic)\n")
    for k in sorted(cat_counts.keys()):
        v = cat_counts[k]
        pct = (float(v) / float(total_tests) * 100.0) if total_tests else 0.0
        md_lines.append(f"- **{k}**: {v} ({pct:.1f}%)\n")
    md_lines.append("\n")

    md_lines.append("## Risk / noise signals\n")
    def _pct(n: int) -> float:
        return (float(n) / float(total_tests) * 100.0) if total_tests else 0.0

    md_lines.append(f"- snapshot_like tests: **{len(snapshot_like)}** ({_pct(len(snapshot_like)):.1f}%)\n")
    md_lines.append(f"- tests with <=1 assert and 0 raises: **{len(low_assert_no_raises)}** ({_pct(len(low_assert_no_raises)):.1f}%)\n")
    md_lines.append(f"- long tests (>=200 LOC): **{len(long_tests)}** ({_pct(len(long_tests)):.1f}%)\n")
    md_lines.append(f"- implicit tests (0 asserts and 0 raises): **{len(implicit)}** ({_pct(len(implicit)):.1f}%)\n\n")

    md_lines.append("## Top 25 longest tests (by LOC)\n")
    md_lines.append(_md_table(longest, 25))
    md_lines.append("\n## Top 25 snapshot-like tests with low asserts (<=1, no raises)\n")
    md_lines.append(_md_table(snap_low, 25))
    md_lines.append("\n## All tests with 0 asserts and 0 raises (implicit)\n")
    md_lines.append(_md_table(implicit_sorted, 50))

    report_md = repo_root / "reports" / "test_manifest_report.md"
    report_json = repo_root / "reports" / "test_manifest_report.json"

    summary = {
        "files": total_files,
        "tests": total_tests,
        "categories": cat_counts,
        "signals": {
            "snapshot_like": len(snapshot_like),
            "low_assert_no_raises": len(low_assert_no_raises),
            "long_tests_ge_200_loc": len(long_tests),
            "implicit_zero_assert_zero_raises": len(implicit),
        },
        "top_longest": [
            {
                "file": t.file,
                "function": t.function,
                "loc": t.loc,
                "asserts": t.asserts,
                "raises": t.raises,
                "snapshot_like": t.snapshot_like,
                "category": t.category,
            }
            for t in longest[:50]
        ],
    }

    _write_md(report_md, "".join(md_lines))
    _write_json(report_json, summary)


if __name__ == "__main__":
    main()
