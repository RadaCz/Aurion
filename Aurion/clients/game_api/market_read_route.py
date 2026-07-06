"""GET /api/game/market/{offers,locks} — extracted from service.py (Phase G)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List


def handle_market_get(handler: Any, path: str, query: Dict[str, List[str]]) -> bool:
    """Handle market read routes. Returns True if path was handled."""
    from clients.game_api.service import _load_json_file

    if path == "/api/game/market/offers":
        try:
            limit = int((query.get("limit") or ["50"])[0] or 50)
        except (OSError, UnicodeDecodeError, ValueError):
            limit = 50
        limit = max(1, min(200, int(limit)))
        wd = Path(handler._get_workdir())
        doc = _load_json_file(wd / "market.json", {"schema": "market_v0", "seq": 1, "offers": {}})
        offers = doc.get("offers") if isinstance(doc, dict) else {}
        items = []
        if isinstance(offers, dict):
            for oid, off in offers.items():
                if not isinstance(off, dict):
                    continue
                if off.get("status") != "OPEN":
                    continue
                it = dict(off)
                it["offer_id"] = str(oid)
                items.append(it)
        items.sort(key=lambda r: int(r.get("created_tick") or 0), reverse=True)
        handler._send_json(200, {"schema": "market_v0", "items": items[:limit]})
        return True

    if path == "/api/game/market/locks":
        wd = Path(handler._get_workdir())
        doc = _load_json_file(wd / "market.json", {"schema": "market_v0", "seq": 1, "offers": {}})
        offers = doc.get("offers") if isinstance(doc, dict) else {}
        w = handler._load_world()
        cur_tick = int((w.get("tick") or 0) if isinstance(w, dict) else 0)
        items = []
        if isinstance(offers, dict):
            for oid, off in offers.items():
                if not isinstance(off, dict):
                    continue
                if off.get("status") != "LOCKED":
                    continue
                lt = int(off.get("locked_tick") or 0)
                items.append({
                    "offer_id": str(oid),
                    "locked_by": off.get("locked_by"),
                    "locked_tick": int(lt),
                    "age_ticks": int(cur_tick) - int(lt),
                    "stale_after_tick": int(lt) + 30,
                    "trade_id": off.get("trade_id"),
                })
        items.sort(key=lambda r: int(r.get("locked_tick") or 0))
        handler._send_json(200, {"schema": "market_locks_v1", "tick": int(cur_tick), "items": items})
        return True

    return False
