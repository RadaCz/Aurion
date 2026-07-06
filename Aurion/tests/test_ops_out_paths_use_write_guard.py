from __future__ import annotations

from pathlib import Path


def test_tools_out_report_export_paths_use_guard_repo_write() -> None:
    """Any CLI path like --out/--report/--export is a footgun.

    Rule: tools that accept these args must route any file writes through
    aurion_core.path_policy.guard_repo_write (or safe_write helpers) so ops/glue
    cannot write into code/doc roots.
    """
    repo = Path(__file__).resolve().parents[1]
    base = repo / "tools"
    offenders: list[str] = []

    for py in base.rglob("*.py"):
        if "__pycache__" in py.parts:
            continue
        s = py.read_text(encoding="utf-8")
        has_cli = ("--out" in s) or ("--report" in s) or ("--export" in s) or ("--output" in s)
        if not has_cli:
            continue
        writes = ("write_text(" in s) or ("write_bytes(" in s) or ("open(" in s and "\"w\"" in s) or ("\"a\"" in s)
        if not writes:
            continue
        if "guard_repo_write" not in s and "guard_repo_write(" not in s:
            offenders.append(str(py))

    assert offenders == [], "Tools with --out/--report/--export must use guard_repo_write:\n" + "\n".join(sorted(offenders))
