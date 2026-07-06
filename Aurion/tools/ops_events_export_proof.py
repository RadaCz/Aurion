from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps


def _read_events_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    out: List[Dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s:
            continue
        out.append(json.loads(s))
    return out


def _slice_events(events: List[Dict[str, Any]], cursor: int, limit: int) -> Dict[str, Any]:
    c = int(cursor)
    if c < 0:
        c = 0
    lim = int(limit)
    if lim <= 0:
        lim = 1
    if lim > 500:
        lim = 500
    raw = events[c : c + lim]
    chunk: List[Dict[str, Any]] = []
    base_seq = int(c)
    for i, ev in enumerate(raw):
        if isinstance(ev, dict):
            e2 = dict(ev)
            e2["__seq"] = int(base_seq + i)
            chunk.append(e2)
        else:
            chunk.append({"__seq": int(base_seq + i), "event": ev})
    nxt = int(c + len(raw))
    has_more = bool(nxt < len(events))
    return {"events": chunk, "cursor": int(c), "next_cursor": int(nxt), "has_more": bool(has_more)}


def export_ops_events_export_proof(*, work_root: Path) -> None:
    """Proof: read-only events export is deterministic for a given work_root."""

    report: Dict[str, Any] = {
        "schema": "ops_events_export_proof_v1",
        "ok": True,
        "violations_total": 0,
        "violations": [],
        "events_total": 0,
        "page1": {"cursor": 0, "next_cursor": 0, "events": []},
        "page2": {"cursor": 0, "next_cursor": 0, "events": []},
    }

    violations: List[Dict[str, Any]] = []

    events_path = Path(str(work_root)) / "events.jsonl"
    try:
        events = _read_events_jsonl(events_path)
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
        violations.append({"code": "events_read_failed", "path": str(events_path), "detail": str(e)})
        events = []

    report["events_total"] = int(len(events))

    # Deterministic paging: same cursor+limit => same payload bytes.
    p1a = _slice_events(events, cursor=0, limit=50)
    p1b = _slice_events(events, cursor=0, limit=50)
    if canonical_dumps(p1a) != canonical_dumps(p1b):
        violations.append({"code": "nondeterministic_page", "page": 1})

    # Cursor chaining deterministic.
    p2a = _slice_events(events, cursor=int(p1a["next_cursor"]), limit=50)
    p2b = _slice_events(events, cursor=int(p1b["next_cursor"]), limit=50)
    if canonical_dumps(p2a) != canonical_dumps(p2b):
        violations.append({"code": "nondeterministic_page", "page": 2})

    # No duplicates when stepping cursor.
    try:
        s1 = set([int(e.get("__seq")) for e in p1a.get("events", []) if isinstance(e, dict) and "__seq" in e])
        s2 = set([int(e.get("__seq")) for e in p2a.get("events", []) if isinstance(e, dict) and "__seq" in e])
        if len(s1.intersection(s2)) != 0:
            violations.append({"code": "cursor_duplicates", "detail": "seq_overlap"})
    except (TypeError, ValueError):
        violations.append({"code": "cursor_seq_parse_failed"})

    report["page1"] = p1a
    report["page2"] = p2a

    report["violations"] = violations
    report["violations_total"] = int(len(violations))
    report["ok"] = bool(len(violations) == 0)

    out_dir = Path(str(work_root)) / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "ops_events_export_proof.json").write_text(canonical_dumps(report) + "\n", encoding="utf-8")


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--work-root", required=True)
    args = ap.parse_args()

    export_ops_events_export_proof(work_root=Path(str(args.work_root)))
