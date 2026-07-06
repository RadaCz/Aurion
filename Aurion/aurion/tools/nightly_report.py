"""Generate nightly report from stack_status.json (MVP 1.0 REAL LOCKDOWN)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


def generate_nightly_report(work_root: Path) -> Dict[str, Any]:
    """Generate nightly report from stack_status.json.
    
    Args:
        work_root: Work root directory
    
    Returns:
        dict with nightly report data
    """
    status_path = work_root / ".aurion" / "status" / "stack_status.json"
    
    if not status_path.exists():
        return {
            "schema": "nightly_report_v1",
            "error": "stack_status.json not found",
        }
    
    try:
        with open(status_path, "r", encoding="utf-8") as f:
            status = json.load(f)
    except (OSError, json.JSONDecodeError, ValueError, TypeError) as e:
        return {
            "schema": "nightly_report_v1",
            "error": f"Failed to read stack_status.json: {e}",
        }
    
    # Extract done markers (last 10, sorted)
    done_dir = work_root / ".aurion" / "status" / "done"
    done_marker_ids = []
    if done_dir.exists():
        done_files = sorted([f for f in done_dir.glob("*.json") if f.is_file()])
        done_marker_ids = [f.stem for f in done_files[-10:]]
    
    # Build report
    report = {
        "schema": "nightly_report_v1",
        "stop_reason": status.get("stop_reason"),
        "done_tasks_total": status.get("roadmap", {}).get("done_tasks", 0),
        "done_markers_count": len(done_marker_ids),
        "oracle_health": {
            "calls": status.get("oracle", {}).get("calls", 0),
            "errors": status.get("oracle", {}).get("errors", 0),
            "timeouts_total": status.get("oracle", {}).get("timeouts_total", 0),
            "cache_hits_total": status.get("oracle", {}).get("cache_hits_total", 0),
            "timeout_exhausted_total": status.get("oracle", {}).get("timeout_exhausted_total", 0),
        },
        "last_10_done_marker_ids": done_marker_ids,
        "cycle": status.get("cycle", 0),
        "counts": status.get("counts", {}),
    }
    
    return report


def write_nightly_report(work_root: Path, report_path: Path) -> None:
    """Write nightly report to file."""
    report = generate_nightly_report(work_root)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, sort_keys=True, indent=2, ensure_ascii=False)
        f.write("\n")


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python -m aurion.tools.nightly_report <work_root> [report_path]")
        sys.exit(1)
    
    work_root = Path(sys.argv[1])
    if len(sys.argv) >= 3:
        report_path = Path(sys.argv[2])
    else:
        report_path = work_root / ".aurion" / "logs" / "nightly_report.json"
    
    write_nightly_report(work_root, report_path)
    print(f"Nightly report written to {report_path}")
