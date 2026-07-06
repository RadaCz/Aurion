from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps


def _activity_path(workdir: str) -> Path:
    return Path(workdir) / "activity_events.jsonl"


def _activity_index_path(workdir: str) -> Path:
    # OPS scope index (do not pollute truth bundle).
    # Best-effort: if workdir/ops exists, keep the index there.
    ops_dir = Path(workdir) / "ops"
    if ops_dir.exists() and ops_dir.is_dir():
        return ops_dir / "activity_index.json"
    return Path(workdir) / "activity_index.json"



def _tail_lines(path: Path, *, max_bytes: int = 256_000) -> List[str]:
    """Read a tail slice of a text file and return lines."""
    if not path.exists():
        return []
    try:
        with path.open("rb") as f:
            f.seek(0, 2)
            size = f.tell()
            start = max(0, size - int(max_bytes))
            f.seek(start)
            data = f.read()
        if start != 0:
            # drop partial first line
            nl = data.find(b"\n")
            if nl != -1:
                data = data[nl+1:]
        txt = data.decode("utf-8", errors="replace")
        return txt.splitlines()
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        try:
            return path.read_text(encoding="utf-8").splitlines()
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            return []



def append_event(
    workdir: str,
    *,
    event_type: str,
    tick: int,
    player_id: Optional[str] = None,
    targets: Optional[List[str]] = None,
    payload: Optional[Dict[str, Any]] = None,
) -> None:
    p = _activity_path(workdir)
    p.parent.mkdir(parents=True, exist_ok=True)
    ev: Dict[str, Any] = {"type": str(event_type), "tick": int(tick)}
    if player_id is not None:
        ev["player_id"] = str(player_id)
    if targets:
        ev["targets"] = [str(x) for x in targets if str(x).strip()]
    if payload:
        ev["payload"] = payload
    with p.open("a", encoding="utf-8") as f:
        # Truth JSONL must be canonical for replay.
        f.write(canonical_dumps(ev) + "\n")

    # Lightweight index (v184): helps the API avoid scanning deep history later.
    try:
        ip = _activity_index_path(workdir)
        idx: Dict[str, Any] = {}
        if ip.exists():
            try:
                idx = json.loads(ip.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                idx = {}
        if not isinstance(idx, dict):
            idx = {}
        idx.setdefault("schema", "activity_index_v0")
        idx["last_tick"] = int(tick)
        idx["count"] = int(idx.get("count") or 0) + 1
        if player_id is not None:
            per = idx.get("per_player")
            if not isinstance(per, dict):
                per = {}
                idx["per_player"] = per
            rec = per.get(str(player_id))
            if not isinstance(rec, dict):
                rec = {}
                per[str(player_id)] = rec
            rec["last_tick"] = int(tick)
            rec["last_type"] = str(event_type)
        # OPS file: still write canonically to keep diffs stable.
        ip.write_text(canonical_dumps(idx) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("ACTIVITY_INDEX_WRITE_FAILED") from e


def list_events(workdir: str, *, player_id: Optional[str], limit: int = 50) -> Dict[str, Any]:
    p = _activity_path(workdir)
    lim = max(1, min(200, int(limit)))
    if not p.exists():
        return {"ok": True, "items": []}

    lines = _tail_lines(p, max_bytes=256_000)
    if not lines:
        return {"ok": True, "items": []}

    pid = str(player_id) if player_id is not None and str(player_id).strip() else None
    out: List[Dict[str, Any]] = []
    for line in reversed(lines[-5000:]):
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("ACTIVITY_EVENT_PARSE_FAILED") from e
        if not isinstance(ev, dict):
            continue
        if pid:
            if str(ev.get("player_id") or "") != pid:
                tgts = ev.get("targets")
                if not (isinstance(tgts, list) and any(str(x) == pid for x in tgts)):
                    continue
        out.append(ev)
        if len(out) >= lim:
            break
    out.reverse()
    return {"ok": True, "items": out}
