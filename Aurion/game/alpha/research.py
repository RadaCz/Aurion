from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional


def _read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {}


def _write_json(path: Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Ensure schema_version for truth governance.
    if isinstance(obj, dict):
        obj.setdefault("schema_version", 1)
        obj.setdefault("schema", "research_v1")
    try:
        from aurion_core.canonical_json import canonical_dumps
        path.write_text(canonical_dumps(obj) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")


def load_tech(repo_root: Path) -> Dict[str, Any]:
    p = repo_root / "game" / "content" / "research" / "tech_v1.json"
    doc = _read_json(p)
    tech = doc.get("tech") if isinstance(doc, dict) else None
    if not isinstance(tech, dict):
        tech = {}
    return {"schema": "research_tech_v1", "tech": tech}


def get_research_state(workdir: str, player_id: str) -> Dict[str, Any]:
    p = Path(workdir) / "research.json"
    doc = _read_json(p)
    items = doc.get("items") if isinstance(doc, dict) else None
    if not isinstance(items, dict):
        items = {}
        doc = {"schema": "research_v1", "items": items}
    st = items.get(player_id)
    if not isinstance(st, dict):
        st = {"completed": [], "claimed": [], "active": None}
        items[player_id] = st
        _write_json(p, doc)
    st.setdefault("completed", [])
    st.setdefault("claimed", [])
    if st.get("active") is not None and not isinstance(st.get("active"), dict):
        st["active"] = None
    return st


def apply_research_start(*, repo_root: Path, workdir: str, player_id: str, tick: int, tech_id: str) -> Dict[str, Any]:
    tech_id = str(tech_id or "").strip()
    if not tech_id:
        return {"ok": False, "code": "missing_tech_id"}

    tech_doc = load_tech(repo_root)
    tech = tech_doc["tech"]
    if tech_id not in tech:
        return {"ok": False, "code": "unknown_tech"}

    p = Path(workdir) / "research.json"
    doc = _read_json(p)
    items = doc.get("items") if isinstance(doc, dict) else None
    if not isinstance(items, dict):
        items = {}
        doc = {"schema": "research_v1", "items": items}

    st = items.get(player_id)
    if not isinstance(st, dict):
        st = {"completed": [], "claimed": [], "active": None}
        items[player_id] = st

    completed = st.get("completed")
    if not isinstance(completed, list):
        completed = []
        st["completed"] = completed

    # Enforce prereqs if present in tech data.
    prereqs = tech.get(tech_id, {}).get("prereqs") if isinstance(tech.get(tech_id), dict) else None
    if isinstance(prereqs, list) and prereqs:
        missing = [str(p) for p in prereqs if str(p) and str(p) not in [str(x) for x in completed]]
        if missing:
            return {"ok": False, "code": "missing_prereq", "detail": {"missing": missing}}

    if tech_id in [str(x) for x in completed if isinstance(x, str)]:
        return {"ok": True, "noop": True, "reason": "already_completed"}

    active = st.get("active")
    if isinstance(active, dict) and active.get("tech_id"):
        return {"ok": False, "code": "research_busy"}

    dur = int(tech[tech_id].get("duration_ticks") or 0)
    dur = max(1, dur)
    end_tick = int(tick) + dur
    st["active"] = {"tech_id": tech_id, "start_tick": int(tick), "end_tick": int(end_tick)}

    _write_json(p, doc)
    return {"ok": True, "started": True, "tech_id": tech_id, "end_tick": end_tick}

def apply_research_claim(*, repo_root: Path, workdir: str, player_id: str, tick: int, tech_id: str) -> Dict[str, Any]:
    tech_id = str(tech_id or '').strip()
    if not tech_id:
        return {'ok': False, 'code': 'missing_tech_id'}

    tech_doc = load_tech(repo_root)
    tech = tech_doc['tech']
    if tech_id not in tech:
        return {'ok': False, 'code': 'unknown_tech'}

    p = Path(workdir) / 'research.json'
    doc = _read_json(p)
    items = doc.get('items') if isinstance(doc, dict) else None
    if not isinstance(items, dict):
        items = {}
        doc = {'schema': 'research_v1', 'items': items}

    st = items.get(player_id)
    if not isinstance(st, dict):
        st = {'completed': [], 'claimed': [], 'active': None}
        items[player_id] = st

    completed = st.get('completed')
    if not isinstance(completed, list):
        completed = []
        st['completed'] = completed
    claimed = st.get('claimed')
    if not isinstance(claimed, list):
        claimed = []
        st['claimed'] = claimed

    if tech_id not in [str(x) for x in completed if isinstance(x, str)]:
        return {'ok': False, 'code': 'not_completed'}

    if tech_id in [str(x) for x in claimed if isinstance(x, str)]:
        return {'ok': True, 'noop': True, 'reason': 'already_claimed'}

    claimed.append(tech_id)
    st['claimed'] = claimed
    _write_json(p, doc)
    return {'ok': True, 'claimed': True, 'tech_id': tech_id, 'tick': int(tick)}



def tick_research(*, repo_root: Path, workdir: str, tick: int) -> List[Dict[str, Any]]:
    """Advance research completions. Returns event payloads (RESEARCH_COMPLETED)."""
    p = Path(workdir) / "research.json"
    doc = _read_json(p)
    items = doc.get("items") if isinstance(doc, dict) else None
    if not isinstance(items, dict):
        return []

    out_events: List[Dict[str, Any]] = []
    changed = False

    for pid, st in list(items.items()):
        if not isinstance(st, dict):
            continue
        active = st.get("active")
        if not isinstance(active, dict):
            continue
        end_tick = int(active.get("end_tick") or 0)
        tech_id = str(active.get("tech_id") or "")
        if tech_id and end_tick and int(tick) >= end_tick:
            completed = st.get("completed")
            if not isinstance(completed, list):
                completed = []
                st["completed"] = completed
            if tech_id not in completed:
                completed.append(tech_id)
            st["active"] = None
            out_events.append({"player_id": str(pid), "tech_id": tech_id, "end_tick": int(end_tick)})
            changed = True

    if changed:
        _write_json(p, doc)
    return out_events


def compute_research_effects(*, repo_root: Path, workdir: str, player_id: str) -> Dict[str, int]:
    """Compute integer additive effects from completed techs."""
    tech_doc = load_tech(repo_root)
    tech = tech_doc["tech"]
    st = get_research_state(workdir, player_id)
    completed = st.get("completed") if isinstance(st, dict) else []
    if not isinstance(completed, list):
        completed = []

    eff: Dict[str, int] = {}
    for tid in completed:
        if not isinstance(tid, str) or tid not in tech:
            continue
        e = tech[tid].get("effects") if isinstance(tech[tid], dict) else None
        if not isinstance(e, dict):
            continue
        for k, v in e.items():
            try:
                eff[str(k)] = int(eff.get(str(k), 0) or 0) + int(v)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                continue
    return eff
