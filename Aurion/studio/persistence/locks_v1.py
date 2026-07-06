"""Studio persistence synchronization V1 (A1.2 deterministic persistence closure).

A single, shared, time-free synchronization primitive for every Studio agent
authority store (order phase/status, approval store, run marker, run sequence,
run log). It replaces the earlier Windows `os.replace` retry loops — which
slept on the wall clock and therefore leaked nondeterminism into the
truth-critical layer — with proper mutual exclusion.

Model:
- one reentrant lock per canonical *workdir* (resolved real path, case-folded)
- every read-modify-write AND every read of that workdir's authority files is
  performed while holding the same lock, so a writer's `tmp + os.replace` can
  never race an in-process reader that still holds the target file open
  (the sole cause of the previous PermissionError retries)
- the atomic `tmp + os.replace` write is preserved; there is no wall-clock
  retry and no busy wait
- cross-process safety continues to rely on the existing single Studio API
  server per workdir contract (the O_EXCL run-marker claim guards the rest)

Two customers may legitimately share an order id / run id in separate per-user
workdirs; keying the lock on the resolved workdir keeps those independent.
"""

from __future__ import annotations

import json
import os
import threading
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps

_REGISTRY_LOCK = threading.Lock()
_WORKDIR_LOCKS: Dict[str, "threading.RLock"] = {}


class MalformedAuthorityState(RuntimeError):
    """An authority store exists but cannot be trusted (unparseable / wrong
    shape). Callers must fail closed — a malformed store is never an empty or
    fresh store. Carries a stable reason code, never file contents or paths."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = str(code or "authority_store_malformed")


def workdir_key(workdir: str) -> str:
    """Canonical, collision-free key for a workdir (resolved + case-folded)."""
    return os.path.normcase(os.path.realpath(str(workdir)))


def workdir_lock(workdir: str) -> "threading.RLock":
    """Return the process-wide reentrant lock for this workdir.

    Reentrant so a compound read-modify-write may nest self-locking helpers.
    """
    key = workdir_key(workdir)
    with _REGISTRY_LOCK:
        lock = _WORKDIR_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _WORKDIR_LOCKS[key] = lock
        return lock


class read_status:
    """Result classes for a locked JSON read (used to distinguish malformed
    from missing — malformed authority state must fail closed, never be
    silently treated as a fresh/stale marker)."""

    MISSING = "missing"
    OK = "ok"
    MALFORMED = "malformed"


def read_json(workdir: str, path: str) -> Dict[str, Any]:
    """Locked read returning ``{"status", "obj"}``.

    - MISSING: file absent
    - OK: parsed dict (``obj``)
    - MALFORMED: present but unreadable / not a JSON object

    A single read under the workdir lock is authoritative: no concurrent
    writer can be mid-``os.replace``, so a parse failure means the bytes are
    genuinely malformed rather than transiently racing.
    """
    with workdir_lock(workdir):
        if not os.path.isfile(path):
            return {"status": read_status.MISSING, "obj": None}
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                obj = json.load(f)
        except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError):
            return {"status": read_status.MALFORMED, "obj": None}
        if not isinstance(obj, dict):
            return {"status": read_status.MALFORMED, "obj": None}
        return {"status": read_status.OK, "obj": obj}


def read_text(workdir: str, path: str) -> Optional[str]:
    """Locked read of raw text; ``None`` when the file is absent."""
    with workdir_lock(workdir):
        if not os.path.isfile(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
        except (OSError, UnicodeDecodeError):
            return None


def write_atomic_text(workdir: str, path: str, text: str) -> None:
    """Locked, atomic ``tmp + os.replace`` write. No wall-clock retry.

    The workdir lock guarantees no in-process reader holds ``path`` open during
    the replace, so the replace cannot fail with a sharing violation. If the
    replace still fails (external interference), the write fails CLOSED: the
    target keeps its previous bytes, the tmp file is removed, and the OSError
    propagates to the caller.
    """
    with workdir_lock(workdir):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        try:
            os.replace(tmp, path)
        except OSError:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise


def write_atomic_json(workdir: str, path: str, obj: Any) -> None:
    """Locked, atomic canonical-JSON write (no trailing newline — callers that
    need one append it themselves via write_atomic_text)."""
    write_atomic_text(workdir, path, canonical_dumps(obj))


def append_line(workdir: str, path: str, line: str) -> None:
    """Locked append of a single line to an append-only log."""
    with workdir_lock(workdir):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(line if line.endswith("\n") else line + "\n")
