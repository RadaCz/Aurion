from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Export a deterministic pytest summary report")
    p.add_argument("--work-root", required=True, help="Work root (writes reports/pytest_summary.json)")
    return p.parse_args()


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError, TypeError):
        return None


def export_pytest_summary(*, work_root: Path) -> Path:
    """Write reports/pytest_summary.json deterministically.

    This collector intentionally does NOT run pytest (too heavy for tooling).
    If a previous summary exists under .aurion/status/pytest_summary.json it uses it,
    otherwise it emits a stable zero-summary.
    """

    status_path = work_root / ".aurion" / "status" / "pytest_summary.json"
    prev = _read_json(status_path)

    # Fallback: if no explicit summary exists, derive from pytest_evidence status.
    # This keeps the summary deterministic and ensures a user-provided JUnit import
    # is reflected without needing a second status file.
    if not isinstance(prev, dict):
        ev_path = work_root / ".aurion" / "status" / "pytest_evidence.json"
        ev = _read_json(ev_path)
        if isinstance(ev, dict) and str(ev.get("schema") or "") == "pytest_evidence_v2":
            prev = {
                "collected": ev.get("collected"),
                "passed": ev.get("passed"),
                "failed": ev.get("failed"),
                "skipped": ev.get("skipped"),
            }

    summary: Dict[str, Any] = {
        "schema": "pytest_summary_v1",
        "collected": 0,
        "passed": 0,
        "failed": 0,
        "skipped": 0,
    }
    if isinstance(prev, dict):
        for k in ("collected", "passed", "failed", "skipped"):
            v = prev.get(k)
            if isinstance(v, int) and v >= 0:
                summary[k] = v

    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out = reports_dir / "pytest_summary.json"
    out.write_text(canonical_dumps(summary), encoding="utf-8")
    return out


def main() -> int:
    args = _parse_args()
    work_root = Path(args.work_root).resolve()
    export_pytest_summary(work_root=work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
