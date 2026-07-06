"""Single source for the current release/doc version identifier."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_VERSION_RE = re.compile(r"^v\d+(?:\.\d+)?(?:_\d+)?$", re.I)


def read_current_version(*, root: Path | None = None) -> str:
    base = root or ROOT
    raw = (base / "VERSION.txt").read_text(encoding="utf-8").strip()
    if not _VERSION_RE.match(raw):
        raise ValueError(f"VERSION.txt invalid: {raw!r}")
    return raw


def version_snapshot_filename(version: str | None = None) -> str:
    ver = version or read_current_version()
    return f"AURION_VERSION_{ver.upper().replace('.', '_')}.txt"


def root_version_snapshot_path(*, root: Path | None = None) -> Path:
    base = root or ROOT
    return base / version_snapshot_filename(read_current_version(root=base))
