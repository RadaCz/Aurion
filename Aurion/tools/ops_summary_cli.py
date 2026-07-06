"""CLI: ops summary.

Usage:
  python -m tools.ops_summary_cli --work-root <path> --queue-root <path>

If omitted, defaults are derived from current working directory.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from aurion.ops.summary_v1 import compute_ops_summary, format_ops_summary_text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-root", default=".", help="Repo root (default: .)")
    ap.add_argument("--work-root", default=None, help="Work root path (default: <repo>/_aurion_work_root)")
    ap.add_argument("--queue-root", default=None, help="Queue root path (default: <repo>/_aurion_queue_root)")
    ap.add_argument("--format", default="text", choices=["text", "json"], help="Output format")
    args = ap.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    work_root = Path(args.work_root).resolve() if args.work_root else (repo_root / "_aurion_work_root")
    queue_root = Path(args.queue_root).resolve() if args.queue_root else (repo_root / "_aurion_queue_root")

    summary = compute_ops_summary(repo_root=repo_root, work_root=work_root, queue_root=queue_root)

    if args.format == "json":
        sys.stdout.write(summary["json"] + "\n")
        return 0

    sys.stdout.write(format_ops_summary_text(summary["data"]) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
