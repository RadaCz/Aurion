"""Ops Summary v1.

Goal
----
Provide a stable, human-readable snapshot of runtime/autonomy state that can be
surfaced by a UI or CLI without scraping logs.

Determinism / stability constraints
----------------------------------
- Same filesystem inputs -> same canonical JSON bytes.
- No wall-clock timestamps.
- Paths are relative and normalized to POSIX separators.

This module is ops/glue scope (not LOCKED core).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps

from aurion.ops.scoreboard_v1 import compute_scoreboard


def _posix_rel(p: Path, root: Path) -> str:
    """Relative path root->p with POSIX separators."""
    try:
        rel = p.relative_to(root)
    except ValueError:
        rel = p
    return str(rel).replace("\\", "/")


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def _candidate_stack_status_paths(work_root: Path) -> List[Path]:
    """Return possible stack supervisor status file locations.

    In most runs the supervisor writes into:

        <work_root>/.aurion/status/stack_status.json

    Some launch wrappers keep a nested workroot directory (e.g. "_aurion_work_root").
    We keep this logic deterministic: a fixed ordered list, first existing wins.
    """

    return [
        work_root / ".aurion" / "status" / "stack_status.json",
        work_root / "_aurion_work_root" / ".aurion" / "status" / "stack_status.json",
    ]


def _find_stack_status_path(work_root: Path) -> Optional[Path]:
    for p in _candidate_stack_status_paths(work_root):
        if p.exists():
            return p
    return None


def compute_ops_summary(
    *,
    repo_root: Path,
    work_root: Path,
    queue_root: Path,
) -> Dict[str, Any]:
    """Compute a stable ops summary dict.

    The summary is safe to expose to humans and UIs. It is derived strictly from
    on-disk JSONs and filesystem structure.
    """

    repo_root = repo_root.resolve()
    work_root = work_root.resolve()
    queue_root = queue_root.resolve()

    scoreboard = compute_scoreboard(repo_root=repo_root, work_root=work_root, queue_root=queue_root)

    status_path = _find_stack_status_path(work_root)
    status = _read_json(status_path) or {}

    # Pull common fields with stable defaults.
    cycle = int(status.get("cycle", 0) or 0)
    counts = status.get("counts") or {}
    budgets = status.get("budgets") or {}
    stop_reason = status.get("stop_reason") or status.get("stop") or ""

    # Human feedback loop metrics: what happened, why did it stop, and what were the budgets.
    feedback = {
        "cycle": cycle,
        "counts": {
            "backlog": int(counts.get("backlog", 0) or 0),
            "done": int(counts.get("done", 0) or 0),
            "failed": int(counts.get("failed", 0) or 0),
            "no_progress": int(counts.get("no_progress", 0) or 0),
            # Some older status formats use these names:
            "created": int(counts.get("created", 0) or 0),
            "policy_rejects": int(counts.get("policy_rejects", 0) or 0),
            "oracle_calls": int(counts.get("oracle_calls", 0) or 0),
            "oracle_timeouts": int(counts.get("oracle_timeouts", 0) or 0),
            "oracle_errors": int(counts.get("oracle_errors", 0) or 0),
        },
        "stop_reason": str(stop_reason),
        "budgets": budgets,
        "status_path": _posix_rel(status_path, work_root) if status_path else "",
    }

    out: Dict[str, Any] = {
        "schema": "ops_summary_v1",
        # Do not surface absolute machine-specific paths: they change across
        # tempdirs/machines and would make summaries non-deterministic.
        # If a UI needs a label, it can treat these as implicit roots.
        "work_root": "<work_root>",
        "queue_root": "<queue_root>",
        "scoreboard": scoreboard,
        "feedback": feedback,
    }

    return out


def compute_ops_summary_canonical_bytes(
    *,
    repo_root: Path,
    work_root: Path,
    queue_root: Path,
) -> bytes:
    """Canonical JSON bytes for deterministic comparisons."""
    obj = compute_ops_summary(repo_root=repo_root, work_root=work_root, queue_root=queue_root)
    return canonical_dumps(obj).encode("utf-8")
