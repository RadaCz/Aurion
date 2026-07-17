"""Slim, signature-keyed cache of the reports/ directory (CONTRACT-11, 2026-07-17).

Why: /api/game/status degraded with world age (0.1 s fresh -> 36.6 s after
~2 h; playtester iteration 3, finding S1) because every status call re-read
the whole reports/ directory several times: quests_v1._count_reports_by_schema
read the newest 500 report files once PER counting quest condition (4x) and
reports_cli.list_reports_for_player read ALL of them. On an aged world that
is ~5 000 file opens per poll, polled every ~3 s.

This module scans reports/ ONCE per directory change and hands both callers
an in-memory slim projection. Correctness properties:

* Deterministic: the cache key is (file_count, newest_name) — a pure
  function of the directory listing; no wall clock, no TTL.
* Incremental: report files are append-only and the fields projected here
  (schema/ids/routing) never change after the initial write (later
  annotations like first-blood rewards only ADD reward fields), so on a
  signature change only files not yet cached are parsed.
* Slim: replay arrays and report bodies are NOT retained — only the fields
  the two callers filter on. Memory stays ~1 KB per report.

Process-local; the game_api service is a single process, and the tick
runner does not use these read paths.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_LOCK = threading.Lock()
# workdir(str) -> {"sig": (count, newest_name), "docs": {name: slim_dict}}
_CACHE: Dict[str, Dict[str, Any]] = {}

_SLIM_KEYS = (
    "schema", "kind", "player_id", "attacker_id", "owner_id",
    "from", "to", "event_id", "tick", "resolve_tick",
)


def _slim(doc: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k in _SLIM_KEYS:
        v = doc.get(k)
        if v is not None:
            out[k] = v
    payload = doc.get("payload")
    if isinstance(payload, dict) and payload.get("player_id") is not None:
        out["payload_player_id"] = payload.get("player_id")
    return out


def _dir_signature(reports_dir: Path) -> Tuple[int, str]:
    count = 0
    newest = ""
    try:
        with os.scandir(reports_dir) as it:
            for e in it:
                name = e.name
                if not name.endswith(".json"):
                    continue
                count += 1
                if name > newest:
                    newest = name
    except OSError:
        return (0, "")
    return (count, newest)


def scan_reports(workdir: str) -> List[Tuple[str, Dict[str, Any]]]:
    """Return [(file_name, slim_doc)] for every report, sorted by file name.

    Re-parses only files that appeared since the previous scan of this
    workdir (append-only directory); unparseable files are kept as {} so a
    bad file never re-parses on every poll.
    """
    wd = Path(str(workdir))
    reports_dir = wd / "reports"
    if not reports_dir.is_dir():
        return []
    sig = _dir_signature(reports_dir)
    key = str(wd)
    with _LOCK:
        entry = _CACHE.get(key)
        if entry is not None and entry.get("sig") == sig:
            docs: Dict[str, Dict[str, Any]] = entry["docs"]
            return sorted(docs.items())
        known: Dict[str, Dict[str, Any]] = dict(entry["docs"]) if entry else {}
    # Parse outside the lock; only new names touch the disk.
    names = set()
    try:
        with os.scandir(reports_dir) as it:
            for e in it:
                if e.name.endswith(".json"):
                    names.add(e.name)
    except OSError:
        return sorted(known.items())
    for name in list(known.keys()):
        if name not in names:
            known.pop(name, None)  # world reset/wipe — drop stale entries
    for name in names:
        if name in known:
            continue
        try:
            doc = json.loads((reports_dir / name).read_text(encoding="utf-8"))
            known[name] = _slim(doc) if isinstance(doc, dict) else {}
        except (OSError, ValueError, TypeError, KeyError,
                json.JSONDecodeError, UnicodeDecodeError):
            known[name] = {}
    with _LOCK:
        _CACHE[key] = {"sig": sig, "docs": known}
    return sorted(known.items())


def count_reports_by_schema(workdir: str, *, schema: str, player_id: str,
                            limit: int = 500) -> int:
    """Same semantics as the old quests_v1._count_reports_by_schema: count
    reports with this schema + player_id among the newest `limit` files
    (by file name order)."""
    items = scan_reports(workdir)
    candidates = items[-int(limit):] if len(items) > int(limit) else items
    pid = str(player_id)
    have = 0
    for _name, r in candidates:
        if str(r.get("schema") or "") != str(schema):
            continue
        if str(r.get("player_id") or "") != pid:
            continue
        have += 1
    return int(have)


def clear_cache(workdir: Optional[str] = None) -> None:
    with _LOCK:
        if workdir is None:
            _CACHE.clear()
        else:
            _CACHE.pop(str(Path(str(workdir))), None)
