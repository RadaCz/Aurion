"""Season stats (v1) - lightweight export for UI/ops.

This module writes an OPS-scoped snapshot derived from SSOT files.
It is intentionally conservative: if reading required files fails, the caller
should treat it as best-effort and continue.

State
-----
Writes:
  workdir/ops/season_stats.json  (schema season_stats_v1)

Determinism
-----------
Only uses tick/world+JSON files in workdir. No wall-clock time.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps


def _read_json(path: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    if not path.exists():
        return dict(default)
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        return dict(default)
    return obj if isinstance(obj, dict) else dict(default)


def _write_json_atomic(path: Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(canonical_dumps(obj) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def write_season_stats(workdir: str, *, tick: int) -> Dict[str, Any]:
    """Compute and write a season stats snapshot.

    Returns the written document.
    """
    wd = Path(workdir)
    world = _read_json(wd / "world.json", {"schema": "world_v0", "tick": int(tick), "stats": {}, "season": {}})
    stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    out: Dict[str, Any] = {
        "schema": "season_stats_v1",
        "tick": int(world.get("tick", tick) or tick),
        "season_id": str(season.get("season_id") or ""),
        "phase": str(season.get("phase") or ""),
        "stats": {str(k): stats[k] for k in sorted(stats.keys())},
    }
    p = wd / "ops" / "season_stats.json"
    _write_json_atomic(p, out)
    return out
