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
        os.replace(tmp, path)
        return

    last_err: PermissionError | None = None
    for _attempt in range(30):
        try:
            os.replace(tmp, path)
            return
        except PermissionError as e:
            last_err = e
            if _attempt == 29:
                raise AssertionError(permission_exhausted_error_code) from e
    if last_err is not None:
        if reraise_final_permission_error:
            raise last_err
        raise AssertionError(permission_exhausted_error_code) from last_err
    os.replace(tmp, path)
