"""Scoped filesystem helpers.

Aurion persistence is divided into scopes:

  - truth: canonical source of reality (hashed via TruthContract)
  - ops:   logs/metrics/status/snapshots (excluded from truth hash)
  - ui_cache: client-side caches/projections (excluded from truth hash)

This module makes the scope explicit at the callsite.
It also enforces that writes land in the expected folder conventions.

NOTE: This is intentionally conservative and small.
Only new code paths are migrated to these helpers in v15.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal


Scope = Literal["truth", "ops", "ui_cache"]


@dataclass(frozen=True)
class ScopePolicy:
    """Folder enforcement rules for each scope."""

    truth_roots: tuple[str, ...] = ("",)  # root of workdir
    ops_root: str = "ops"
    ui_cache_root: str = "ui_cache"

    def assert_path_allowed(self, workdir: Path, scope: Scope, path: Path) -> None:
        rel = path
        if path.is_absolute():
            rel = path.relative_to(workdir)
        rel_posix = rel.as_posix()

        if scope == "ops":
            if not (rel_posix == self.ops_root or rel_posix.startswith(self.ops_root + "/")):
                raise ValueError(f"ops write outside ops/: {rel_posix}")
        elif scope == "ui_cache":
            if not (rel_posix == self.ui_cache_root or rel_posix.startswith(self.ui_cache_root + "/")):
                raise ValueError(f"ui_cache write outside ui_cache/: {rel_posix}")
        elif scope == "truth":
            # Truth can be written at root or below; explicit allowlist is handled elsewhere.
            if rel_posix.startswith(self.ops_root + "/") or rel_posix.startswith(self.ui_cache_root + "/"):
                raise ValueError(f"truth write into non-truth scope: {rel_posix}")
        else:
            raise ValueError(f"unknown scope: {scope}")


_POLICY = ScopePolicy()


def write_text(workdir: Path, scope: Scope, rel_path: str, text: str, *, encoding: str = "utf-8") -> Path:
    p = (workdir / rel_path)
    _POLICY.assert_path_allowed(workdir, scope, p)
    p.parent.mkdir(parents=True, exist_ok=True)
    # Force LF newlines for cross-OS determinism (Windows would otherwise write CRLF).
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    with p.open("w", encoding=encoding, newline="\n") as f:
        f.write(norm)
    return p


def write_json(workdir: Path, scope: Scope, rel_path: str, obj: Any) -> Path:
    # Truth scope must be byte-stable canonical JSON (used by proofs/hashes/replay).
    # Ops/ui_cache may remain human-readable, but must still be deterministic.
    if scope == "truth":
        from aurion_core.canonical_json import canonical_dumps
        payload = canonical_dumps(obj) + "\n"
    else:
        payload = json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    return write_text(workdir, scope, rel_path, payload)
