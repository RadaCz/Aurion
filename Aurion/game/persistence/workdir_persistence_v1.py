"""Per-workdir single-writer lock and canonical atomic JSON replace."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps
from aurion_core.truth import TruthContract

_WORKDIR_LOCKS: Dict[str, threading.RLock] = {}
_WORKDIR_LOCKS_META = threading.Lock()


def get_workdir_lock(workdir: str) -> threading.RLock:
    """Return a per-workdir reentrant lock (safe for nested write-side calls)."""
    key = str(workdir)
    with _WORKDIR_LOCKS_META:
        if key not in _WORKDIR_LOCKS:
            _WORKDIR_LOCKS[key] = threading.RLock()
        return _WORKDIR_LOCKS[key]


def write_json_atomic(
    path: Path,
    data: Any,
    *,
    non_truth_schema_error_code: str = "WORKDIR_JSON_WRITE_SCHEMA_FAILED",
    permission_exhausted_error_code: str = "WORKDIR_JSON_WRITE_PERMISSION_FAILED",
    reraise_final_permission_error: bool = False,
) -> None:
    """Write JSON deterministically and atomically (tmp sibling + os.replace)."""
    fname = path.name
    truth_names = {Path(rel).name for rel in TruthContract.v1().truth_files}
    is_truth = fname in truth_names

    if is_truth:
        from aurion_core.schema_registry import ensure_schema_version, validate_doc

        data = ensure_schema_version(fname, data)
        validate_doc(fname, data)
    else:
        try:
            from aurion_core.schema_registry import ensure_schema_version, validate_doc

            data = ensure_schema_version(fname, data)
            validate_doc(fname, data)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError(non_truth_schema_error_code) from e

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(canonical_dumps(data) + "\n")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(data, ensure_ascii=False, sort_keys=True) + "\n")

    if is_truth:
        # Truth files stay fail-loud, but Windows transiently denies the
        # replace while any reader holds the destination open (WinError 5) —
        # observed live pausing a world tick mid-onboarding. Bounded retry,
        # then the original loud error.
        _replace_with_retry(tmp, path)
        return

    try:
        _replace_with_retry(tmp, path)
    except PermissionError as e:
        # Recorded contract (test_workdir_persistence_parity_v1): non-truth
        # exhaustion surfaces as AssertionError carrying the CALLER's code
        # (tick_runner passes its own). The reraise flag predates that
        # contract and stays accepted for API compatibility.
        raise AssertionError(permission_exhausted_error_code) from e


def _replace_with_retry(tmp: Path, path: Path, *, attempts: int = 30) -> None:
    """os.replace with a bounded PermissionError retry (no sleep — the
    determinism guard bans wall-clock control here; a spin absorbs the
    common sub-millisecond reader window, and on exhaustion the error
    propagates to the caller)."""
    for attempt in range(int(attempts)):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt >= int(attempts) - 1:
                raise
