from __future__ import annotations

import hashlib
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
        try:
            ev = json.loads(s)
        except (json.JSONDecodeError, TypeError, ValueError):
            continue
        if isinstance(ev, dict):
            out.append(ev)
    return out


def _filter_outbox(events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    allowed_prefixes = [
        "ORDER_",
        "PAYMENT_",
        "DELIVERY_",
        "TRAVEL_",
        "EXPEDITION_",
        "DUNGEON_",
        "SCOUT_",
        "RAID_",
        "ATTACK_",
        "ALLIANCE_",
    ]

    filtered: List[Dict[str, Any]] = []
    for ev in events:
        et = ev.get("type")
        if not isinstance(et, str):
            continue
        ok = False
        for pfx in allowed_prefixes:
            if et.startswith(pfx):
                ok = True
                break
        if ok:
            filtered.append(ev)
    return filtered


def _slice(events: List[Dict[str, Any]], cursor: int, limit: int) -> Dict[str, Any]:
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
        e2 = dict(ev)
        e2["__seq"] = int(base_seq + i)
        payload_bytes = canonical_dumps(e2).encode("utf-8")
        e2["__sig"] = hashlib.sha256(payload_bytes).hexdigest()
        chunk.append(e2)

    nxt = int(c + len(raw))
    has_more = bool(nxt < len(events))
    return {"events": chunk, "cursor": int(c), "next_cursor": int(nxt), "has_more": bool(has_more)}


def export_ops_outbox_proof(*, work_root: Path) -> None:
    report: Dict[str, Any] = {
        "schema": "ops_outbox_proof_v1",
        "ok": True,
        "violations_total": 0,
        "violations": [],
        "events_total": 0,
        "page1": {"cursor": 0, "next_cursor": 0, "events": []},
        "page2": {"cursor": 0, "next_cursor": 0, "events": []},
    }

    violations: List[Dict[str, Any]] = []

    events_path = Path(str(work_root)) / "events.jsonl"
    events = _filter_outbox(_read_events_jsonl(events_path))
    report["events_total"] = int(len(events))

    p1a = _slice(events, cursor=0, limit=50)
    p1b = _slice(events, cursor=0, limit=50)
    if canonical_dumps(p1a) != canonical_dumps(p1b):
        violations.append({"code": "nondeterministic_page", "page": 1})

    p2a = _slice(events, cursor=int(p1a["next_cursor"]), limit=50)
    p2b = _slice(events, cursor=int(p1b["next_cursor"]), limit=50)
    if canonical_dumps(p2a) != canonical_dumps(p2b):
        violations.append({"code": "nondeterministic_page", "page": 2})

    try:
        s1 = set([int(e.get("__seq")) for e in p1a.get("events", []) if isinstance(e, dict) and "__seq" in e])
        s2 = set([int(e.get("__seq")) for e in p2a.get("events", []) if isinstance(e, dict) and "__seq" in e])
        if len(s1.intersection(s2)) != 0:
            violations.append({"code": "cursor_duplicates", "detail": "seq_overlap"})
    except (TypeError, ValueError):
        violations.append({"code": "cursor_seq_parse_failed"})

    # Signature presence check
    for ev in p1a.get("events", []):
        if not isinstance(ev, dict):
            continue
        if not isinstance(ev.get("__sig"), str):
            violations.append({"code": "missing_sig"})
            break

    report["page1"] = p1a
    report["page2"] = p2a
    report["violations"] = violations
    report["violations_total"] = int(len(violations))
    report["ok"] = bool(len(violations) == 0)

    out_dir = Path(str(work_root)) / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "ops_outbox_proof.json").write_text(canonical_dumps(report) + "\n", encoding="utf-8")


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--work-root", required=True)
    args = ap.parse_args()

    export_ops_outbox_proof(work_root=Path(str(args.work_root)))
