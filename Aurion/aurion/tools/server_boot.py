"""aurion.tools.server_boot

One-button boot for Aurion MVP 1.0.

Provides clean boot (archive workroot, not delete) and safe budgets preset.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from aurion.tools.work_root_resolver import resolve_work_root


def _archive_workroot(work_root: Path) -> None:
    """Archive workroot to .aurion/archive/workroot_<cycle>/ (clean boot, not delete).
    
    Moves workroot contents to archive, preserving history for forensic analysis.
    """
    if not work_root.exists():
        return
    
    archive_dir = work_root / ".aurion" / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    
    # Find next archive cycle number
    existing_archives = sorted([d for d in archive_dir.iterdir() if d.is_dir() and d.name.startswith("workroot_")])
    if existing_archives:
        last_num = int(existing_archives[-1].name.split("_")[-1]) if existing_archives[-1].name.split("_")[-1].isdigit() else 0
        next_num = last_num + 1
    else:
        next_num = 1
    
    archive_target = archive_dir / f"workroot_{next_num:04d}"
    
    # Archive key directories (preserve .aurion structure)
    dirs_to_archive = [
        "studio_work",
        "game_work",
        "queue",
    ]
    
    for dir_name in dirs_to_archive:
        src = work_root / dir_name
        if src.exists():
            dst = archive_target / dir_name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
    
    # Archive .aurion/status (but keep .aurion structure)
    status_src = work_root / ".aurion" / "status"
    if status_src.exists():
        status_dst = archive_target / ".aurion" / "status"
        status_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(status_src), str(status_dst))
    
    print(f"[SERVER_BOOT] Archived workroot to {archive_target}")


def _get_safe_budgets() -> Dict[str, int]:
    """Get safe budgets preset for MVP 1.0."""
    return {
        "max_oracle_calls_total": 50,
        "max_failed_items_per_cycle": 5,
        "max_consecutive_no_progress_cycles": 10,
        "max_oracle_timeouts_total": 20,
        "budget_oracle_calls_per_cycle": 3,
        "oracle_timeout_seconds": 180,
    }


def main(argv: Optional[list[str]] = None) -> int:
    """One-button boot for Aurion MVP 1.0."""
    ap = argparse.ArgumentParser(description="Aurion MVP 1.0 Server Boot")
    ap.add_argument("--queue-root", type=Path, help="Queue root (default: <work-root>/queue)")
    ap.add_argument("--work-root", type=Path, help="Work root (default: resolve from cwd)")
    ap.add_argument("--clean", action="store_true", help="Clean boot: archive workroot before start")
    ap.add_argument("--no-clean", action="store_true", help="Skip clean boot (keep existing workroot)")
    ap.add_argument("--cycles", type=int, default=0, help="Max cycles (0 = infinite, default: 0)")
    ap.add_argument("--max-cycles", type=int, default=0, help="Max cycles (alias for --cycles, default: 0)")
    ap.add_argument("--dry-run", action="store_true", help="Dry run mode (no network calls)")
    ap.add_argument("--enable", nargs="+", choices=["studio", "game", "organism", "oracle_poller", "roadmap"], default=["studio", "game", "organism", "roadmap"], help="Enabled components (default: studio game organism roadmap)")
    ap.add_argument("--mode", choices=["dev", "prod"], default="prod", help="Mode: dev or prod (default: prod)")
    
    # PART 4.1: Budget overrides
    safe_budgets = _get_safe_budgets()
    ap.add_argument("--max-oracle-calls-total", type=int, default=safe_budgets["max_oracle_calls_total"], help=f"Max total oracle calls (default: {safe_budgets['max_oracle_calls_total']})")
    ap.add_argument("--max-failed-items-per-cycle", type=int, default=safe_budgets["max_failed_items_per_cycle"], help=f"Max failed items per cycle (default: {safe_budgets['max_failed_items_per_cycle']})")
    ap.add_argument("--max-consecutive-no-progress-cycles", type=int, default=safe_budgets["max_consecutive_no_progress_cycles"], help=f"Max consecutive no-progress cycles (default: {safe_budgets['max_consecutive_no_progress_cycles']})")
    ap.add_argument("--max-oracle-timeouts-total", type=int, default=safe_budgets["max_oracle_timeouts_total"], help=f"Max total oracle timeouts (default: {safe_budgets['max_oracle_timeouts_total']})")
    ap.add_argument("--budget-oracle-calls-per-cycle", type=int, default=safe_budgets["budget_oracle_calls_per_cycle"], help=f"Oracle call budget per cycle (default: {safe_budgets['budget_oracle_calls_per_cycle']})")
    ap.add_argument("--oracle-timeout-seconds", type=int, default=safe_budgets["oracle_timeout_seconds"], help=f"Oracle timeout seconds (default: {safe_budgets['oracle_timeout_seconds']})")
    
    ns = ap.parse_args(argv)
    
    # PART 4.1: Use --max-cycles if provided, otherwise --cycles
    max_cycles = ns.max_cycles if ns.max_cycles > 0 else ns.cycles
    
    # Resolve work_root
    if ns.work_root is None:
        ns.work_root = resolve_work_root(Path.cwd())
    else:
        ns.work_root = resolve_work_root(ns.work_root)
    
    # Resolve queue_root
    if ns.queue_root is None:
        ns.queue_root = ns.work_root / "queue"
    else:
        ns.queue_root = ns.queue_root.resolve()
    
    # Ensure directories exist
    ns.work_root.mkdir(parents=True, exist_ok=True)
    ns.queue_root.mkdir(parents=True, exist_ok=True)
    (ns.queue_root / "backlog").mkdir(exist_ok=True)
    (ns.queue_root / "done").mkdir(exist_ok=True)
    (ns.queue_root / "failed").mkdir(exist_ok=True)
    
    # Clean boot (archive workroot)
    if ns.clean and not ns.no_clean:
        print("[SERVER_BOOT] Clean boot: archiving workroot...")
        _archive_workroot(ns.work_root)
    
    # PART 4.1: Build final budgets (safe defaults + overrides)
    safe_budgets = _get_safe_budgets()
    final_budgets = {
        "max_oracle_calls_total": ns.max_oracle_calls_total,
        "max_failed_items_per_cycle": ns.max_failed_items_per_cycle,
        "max_consecutive_no_progress_cycles": ns.max_consecutive_no_progress_cycles,
        "max_oracle_timeouts_total": ns.max_oracle_timeouts_total,
        "budget_oracle_calls_per_cycle": ns.budget_oracle_calls_per_cycle,
        "oracle_timeout_seconds": ns.oracle_timeout_seconds,
    }
    
    # Build supervisor command
    repo_root = Path(__file__).resolve().parents[2]
    cmd = [
        sys.executable,
        "-m",
        "aurion.tools.stack_supervisor",
        str(ns.queue_root),
        str(ns.work_root),
        "--enable",
    ] + list(ns.enable) + [
        "--mode", ns.mode,
        "--max-cycles", str(max_cycles),
        "--max-oracle-calls-total", str(final_budgets["max_oracle_calls_total"]),
        "--max-failed-items-per-cycle", str(final_budgets["max_failed_items_per_cycle"]),
        "--max-consecutive-no-progress-cycles", str(final_budgets["max_consecutive_no_progress_cycles"]),
        "--max-oracle-timeouts-total", str(final_budgets["max_oracle_timeouts_total"]),
        "--budget-oracle-calls-per-cycle", str(final_budgets["budget_oracle_calls_per_cycle"]),
        "--oracle-timeout-seconds", str(final_budgets["oracle_timeout_seconds"]),
    ]
    
    if ns.dry_run:
        cmd.append("--dry-run")
    
    # PART 4.1: Print final budgets (with overrides if any)
    print("[SERVER_BOOT] Starting supervisor with budgets:")
    for key, value in final_budgets.items():
        default_value = safe_budgets.get(key, value)
        override_marker = " (override)" if value != default_value else ""
        print(f"  {key}: {value}{override_marker}")
    print(f"[SERVER_BOOT] Command: {' '.join(cmd)}")
    
    # Write nightly report (if cycles > 0)
    report_path = ns.work_root / ".aurion" / "logs" / "nightly_report.json"
    if ns.cycles > 0:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report = {
            "schema": "nightly_report_v1",
            "cycles": max_cycles,
            "budgets": final_budgets,
            "enabled": list(ns.enable),
            "clean_boot": ns.clean and not ns.no_clean,
        }
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, sort_keys=True, ensure_ascii=False, indent=2)
        print(f"[SERVER_BOOT] Nightly report written to {report_path}")
    
    # Run supervisor
    try:
        result = subprocess.run(cmd, cwd=str(repo_root))
        return result.returncode
    except KeyboardInterrupt:
        print("\n[SERVER_BOOT] Interrupted by user")
        return 0
    except (OSError, ValueError, TypeError) as e:
        print(f"[SERVER_BOOT] Fatal error: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
