from __future__ import annotations

"""Content pack v1 (deterministic templates).

This module is intentionally read-only: it only loads templates from
game/content/content_pack_v1.json.
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _read_json(p: Path) -> Dict[str, Any]:
    obj = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("content_pack_v1 must be dict")
    return obj


def load_content_pack_v1() -> Dict[str, Any]:
    p = _repo_root() / "game" / "content" / "content_pack_v1.json"
    doc = _read_json(p)
    if str(doc.get("schema") or "") != "content_pack_v1":
        raise ValueError("content_pack_v1 schema mismatch")
    return doc


def list_npc_templates_v1() -> List[Dict[str, Any]]:
    doc = load_content_pack_v1()
    ts = doc.get("npc_templates")
    if not isinstance(ts, list):
        return []
    out: List[Dict[str, Any]] = []
    for t in ts:
        if isinstance(t, dict):
            out.append(t)
    # Deterministic ordering.
    out = sorted(out, key=lambda r: str(r.get("id") or ""))
    return out


def get_template_by_id(template_id: str) -> Optional[Dict[str, Any]]:
    tid = str(template_id)
    for t in list_npc_templates_v1():
        if str(t.get("id") or "") == tid:
            return t
    return None
