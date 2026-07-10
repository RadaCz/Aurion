"""Research surface v1 — catalog + queue for play.html (read-only)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

_SCHEMA = "research_surface_v1"
_TECH_PATH = Path(__file__).resolve().parents[1] / "content" / "research" / "tech_v1.json"

# Starter catalog shown in village panel (golden-loop relevant)
_CATALOG_KEYS = (
    "industry_1",
    "logistics_1",
    "intel_logistics_scouts",
    "economy_craft_artisan",
    "pve_mastery_scavenger",
    "warfare_1",
)


def _load_tech() -> Dict[str, Dict[str, Any]]:
    if not _TECH_PATH.is_file():
        return {}
    doc = json.loads(_TECH_PATH.read_text(encoding="utf-8"))
    tech = doc.get("tech") if isinstance(doc, dict) else {}
    return tech if isinstance(tech, dict) else {}


def _tech_status(
    key: str,
    *,
    done: set,
    active_key: str,
    lab_lv: int,
    prereqs: Optional[List[str]] = None,
) -> str:
    if key in done:
        return "completed"
    if active_key and key == active_key:
        return "active"
    if lab_lv < 1:
        return "locked_lab"
    missing = [p for p in (prereqs or []) if str(p) not in done]
    if missing:
        return "locked_prereq"
    return "available"


def _tech_depth(key: str, tech: Dict[str, Dict[str, Any]], cache: Dict[str, int]) -> int:
    if key in cache:
        return cache[key]
    spec = tech.get(key) if isinstance(tech.get(key), dict) else {}
    prereqs = spec.get("prereqs") if isinstance(spec.get("prereqs"), list) else []
    if not prereqs:
        cache[key] = 0
        return 0
    depth = 1 + max(_tech_depth(str(p), tech, cache) for p in prereqs if str(p) in tech)
    cache[key] = depth
    return depth


def _node_entry(
    key: str,
    spec: Dict[str, Any],
    *,
    done: set,
    active_key: str,
    lab_lv: int,
    depth: int,
) -> Dict[str, Any]:
    prereqs = spec.get("prereqs") if isinstance(spec.get("prereqs"), list) else []
    prereq_keys = [str(p) for p in prereqs]
    status = _tech_status(
        key, done=done, active_key=active_key, lab_lv=lab_lv, prereqs=prereq_keys,
    )
    return {
        "research_key": key,
        "label_key": f"research.{key}",
        "name": str(spec.get("name") or key),
        # Travian spine B3: the effect text already lives in tech_v1.json (spec["desc"])
        # but was never projected onto the node the UI actually reads. No cost field
        # exists in this content — research is free, gated by lab level + prereq +
        # duration only (verified against tech_v1.json); never fabricate one.
        "desc": str(spec.get("desc") or ""),
        "duration_ticks": int(spec.get("duration_ticks") or 0),
        "status": status,
        "prereqs": prereq_keys,
        "unlocks": [],  # filled in by build_research_surface (needs the full node set)
        "depth": int(depth),
    }


def build_research_surface(
    *,
    village_buildings: Optional[Dict[str, int]] = None,
    research_done: Optional[List[str]] = None,
    research_active: bool = False,
    research_queue: Optional[List[Dict[str, Any]]] = None,
    tick: int = 0,
) -> Dict[str, Any]:
    """Project research tree teaser + queue for UI."""
    blds = village_buildings if isinstance(village_buildings, dict) else {}
    # v710: the ONE physical building — the workshop/Forge (Kovárna, ebbc78a),
    # the key the village slot actually builds — satisfies the lab gate. The
    # research_lab key had NO village slot, so the tech tree was permanently
    # unreachable through the UI. Read-time projection; the engine's
    # RESEARCH_START never gated on a building.
    lab_lv = max(int(blds.get("research_lab") or 0), int(blds.get("workshop") or 0))
    done = {str(x) for x in (research_done or []) if isinstance(x, str) and x}
    queue = research_queue if isinstance(research_queue, list) else []
    active_key = ""
    finish_tick = 0
    ticks_left = 0
    if queue and isinstance(queue[0], dict):
        active_key = str(queue[0].get("research_key") or "")
        finish_tick = int(queue[0].get("finish_tick") or 0)
        ticks_left = max(0, finish_tick - int(tick or 0))

    tech = _load_tech()
    depth_cache: Dict[str, int] = {}
    tree: List[Dict[str, Any]] = []
    for key in sorted(tech.keys()):
        spec = tech.get(key) if isinstance(tech.get(key), dict) else {}
        depth = _tech_depth(key, tech, depth_cache)
        tree.append(_node_entry(
            key, spec, done=done, active_key=active_key, lab_lv=lab_lv, depth=depth,
        ))
    tree.sort(key=lambda n: (int(n.get("depth") or 0), str(n.get("research_key") or "")))

    # unlocks = inverse of prereqs (a real, derivable relationship — not a second
    # invented dataset): node A "unlocks" node B whenever B lists A as a prereq.
    for node in tree:
        node_key = str(node.get("research_key") or "")
        node["unlocks"] = sorted(
            str(other.get("research_key") or "") for other in tree
            if node_key in (other.get("prereqs") or [])
        )

    catalog: List[Dict[str, Any]] = []
    tree_by_key = {str(n.get("research_key") or ""): n for n in tree}
    for key in _CATALOG_KEYS:
        node = tree_by_key.get(key)
        if node:
            catalog.append(dict(node))

    return {
        "schema": _SCHEMA,
        "has_lab": lab_lv >= 1,
        "lab_level": lab_lv,
        "research_active": bool(research_active),
        "active_key": active_key,
        "finish_tick": finish_tick,
        "ticks_left": ticks_left,
        "completed_count": len(done),
        "catalog": catalog,
        "tree": tree,
        "tree_node_count": len(tree),
        "visible": lab_lv >= 1 or bool(research_active) or len(done) > 0,
    }
