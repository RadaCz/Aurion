from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps

from tools.nondeterminism_report import scan


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Export deterministic nondeterminism report as JSON")
    p.add_argument("--work-root", required=True, help="Work root (writes reports/nondeterminism_report.json)")
    return p.parse_args()


def export_nondeterminism_report(*, repo_root: Path, work_root: Path) -> Path:
    truth, ops, legacy = scan(repo_root)

    def _mk_entry(*, f: Any, scope: str, reason: str) -> Dict[str, Any]:
        rel = str(getattr(f, "rel"))
        lineno = int(getattr(f, "lineno"))
        kind = str(getattr(f, "kind"))
        line = str(getattr(f, "line"))
        return {
            "code": kind,
            "path": rel,
            "lineno": lineno,
            "reason": str(reason),
            "scope": str(scope),
            "line": line,
        }

    def _ser(items: List[Any]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for f in items:
            out.append(
                {
                    "rel": str(getattr(f, "rel")),
                    "lineno": int(getattr(f, "lineno")),
                    "kind": str(getattr(f, "kind")),
                    "line": str(getattr(f, "line")),
                }
            )
        return out

    blockers = [_mk_entry(f=f, scope="truth_critical", reason="nondeterminism_pattern_in_truth_scope") for f in truth]
    warnings = [_mk_entry(f=f, scope="ops", reason="nondeterminism_pattern_in_ops_scope") for f in ops] + [
        _mk_entry(f=f, scope="legacy", reason="nondeterminism_pattern_in_legacy_scope") for f in legacy
    ]

    report: Dict[str, Any] = {
        "schema": "nondeterminism_report_v2",
        "ok": len(blockers) == 0,
        "blockers_total": len(blockers),
        "warnings_total": len(warnings),
        "blockers": blockers,
        "warnings": warnings,
        # Back-compat surface (kept for debugging/UI and to avoid breaking existing readers).
        "truth_findings_count": len(truth),
        "ops_findings_count": len(ops),
        "legacy_findings_count": len(legacy),
        "truth_findings": _ser(truth),
        "ops_findings": _ser(ops),
        "legacy_findings": _ser(legacy),
    }

    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out = reports_dir / "nondeterminism_report.json"
    out.write_text(canonical_dumps(report), encoding="utf-8")
    return out


def main() -> int:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(args.work_root).resolve()
    export_nondeterminism_report(repo_root=repo_root, work_root=work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
