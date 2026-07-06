"""Mid-game surface v1 — Act II/III UI chips (read-only, deterministic)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

_SCHEMA = "midgame_surface_v1"


def _scouts_sent(
    player_feed: Optional[List[Dict[str, Any]]],
    session_moment: Optional[Dict[str, Any]],
) -> int:
    sm = session_moment if isinstance(session_moment, dict) else {}
    try:
        n = int(sm.get("scouts_sent") or 0)
    except (TypeError, ValueError):
        n = 0
    if n > 0:
        return n
    feed = player_feed if isinstance(player_feed, list) else []
    return sum(1 for it in feed if isinstance(it, dict) and str(it.get("kind") or "") == "SCOUT_RESULT")


def build_midgame_surface(
    *,
    content_arc: Optional[Dict[str, Any]] = None,
    player_feed: Optional[List[Dict[str, Any]]] = None,
    session_moment: Optional[Dict[str, Any]] = None,
    market_suggestion: Optional[Dict[str, Any]] = None,
    salvage_suggestion: Optional[Dict[str, Any]] = None,
    craft_suggestion: Optional[Dict[str, Any]] = None,
    dungeon_suggestion: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Project mid-game teasers for play.html (no mechanics)."""
    arc = content_arc if isinstance(content_arc, dict) else {}
    sm = session_moment if isinstance(session_moment, dict) else {}
    ms = market_suggestion if isinstance(market_suggestion, dict) else {}
    sal = salvage_suggestion if isinstance(salvage_suggestion, dict) else {}
    craft = craft_suggestion if isinstance(craft_suggestion, dict) else {}
    dun = dungeon_suggestion if isinstance(dungeon_suggestion, dict) else {}

    try:
        act = int(arc.get("act") or 1)
    except (TypeError, ValueError):
        act = 1

    scouts = _scouts_sent(player_feed, sm)
    chips: List[Dict[str, Any]] = []

    if scouts >= 1:
        dt = sm.get("depth_tease") if isinstance(sm.get("depth_tease"), dict) else {}
        dx, dy = dun.get("x"), dun.get("y")
        hint = str(dt.get("hint") or "")
        if not hint and dx is not None and dy is not None:
            hint = f"Ruiny poblíž ({dx},{dy}) — odemkneš po prvním vítězství."
        elif not hint:
            hint = "Po prvním vítězství odemkneš dungeon výpravu."
        label = str(dt.get("label") or "🏚️ Dungeon rumor")
        chips.append({
            "id": "dungeon_rumor",
            "kind": "dungeon",
            "label": label,
            "hint": hint,
            "act_min": 1,
            "pinned": True,
        })

    ng = ms.get("npc_give") if isinstance(ms.get("npc_give"), dict) else {}
    nw = ms.get("npc_want") if isinstance(ms.get("npc_want"), dict) else {}
    if act >= 2 and ng and nw:
        g_str = ", ".join(f"{int(v)} {k}" for k, v in sorted(ng.items()) if int(v or 0) > 0)
        r_str = ", ".join(f"{int(v)} {k}" for k, v in sorted(nw.items()) if int(v or 0) > 0)
        chips.append({
            "id": "market_npc",
            "kind": "market",
            "label": "🛒 NPC obchod",
            "hint": f"Vyměň {r_str} → {g_str}" if r_str and g_str else "Obchodník má nabídku — jedno kliknutí v Situation panelu.",
            "act_min": 2,
            "pinned": False,
        })

    if act >= 3 and sal:
        chips.append({
            "id": "salvage_tease",
            "kind": "salvage",
            "label": str(sal.get("label") or "🔧 Rozlož loot"),
            "hint": str(sal.get("hint") or "Loot z dungeonu → střepy pro crafting."),
            "act_min": 3,
            "pinned": False,
        })

    if act >= 3 and craft:
        chips.append({
            "id": "craft_tease",
            "kind": "craft",
            "label": str(craft.get("label") or "⚒️ Vykovat ze střepů"),
            "hint": str(craft.get("hint") or "Použij střepy z rozloženého lootu."),
            "act_min": 3,
            "pinned": False,
        })

    return {
        "schema": _SCHEMA,
        "act": act,
        "scouts_sent": scouts,
        "chips": chips,
    }
