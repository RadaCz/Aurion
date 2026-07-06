"""Market API routes (create_offer, list_offers, accept_offer) — extracted from service.py (Phase G)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs


def handle_market_get_api(handler: Any, path: str, u: Any) -> bool:
    """Handle legacy market endpoints mounted on do_GET. Returns True if handled."""
    from clients.game_api.service import _get_client_request_id_or_fail

    if path == "/api/game/market/create_offer":
        q = parse_qs(u.query or "")
        p = (q.get("player_id") or [""])[0]
        player_id = str(p or "").strip()
        if not player_id:
            handler._send_json(400, {"error": "missing_player_id"})
            return True
        workdir = handler._resolve_workdir(u, player_id=player_id)
        try:
            body = handler._read_json_body()
            try:
                client_request_id = _get_client_request_id_or_fail(body)
            except ValueError:
                handler._send_json(400, {"error": "missing_client_request_id"})
                return True
            give = body.get("give") if isinstance(body, dict) else None
            get_res = body.get("get") if isinstance(body, dict) else None
            if not give or not get_res:
                handler._send_json(400, {"error": "missing_give_or_get"})
                return True
            from game.mvp.market import create_offer, MarketError
            result = create_offer(str(workdir), player_id=player_id, give=give, get=get_res,
                                    client_tx_id=client_request_id)
            handler._send_json(200, result)
        except MarketError as e:
            meta = e.meta if hasattr(e, "meta") and e.meta else None
            handler._send_json(400, {"error": e.code, "detail": e.detail, "meta": meta})
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            handler._send_json(500, {"error": "market_internal", "detail": str(e)})
        return True

    if path == "/api/game/market/list_offers":
        q = parse_qs(u.query or "")
        p = (q.get("player_id") or [""])[0]
        player_id = str(p or "").strip() or "any"
        workdir = handler._resolve_workdir(u, player_id=player_id)
        status = str((q.get("status") or ["OPEN"])[0] or "OPEN").strip().upper()
        if status not in ("OPEN", "TAKEN", "EXPIRED", "LOCKED", "ALL"):
            status = "OPEN"
        try:
            limit = int((q.get("limit") or ["0"])[0] or 0)
        except (OSError, ValueError, TypeError):
            limit = 0
        limit = max(0, min(200, int(limit)))
        filter_player_id = str((q.get("filter_player_id") or [""])[0] or "").strip() or None
        try:
            from game.mvp.market import list_offers, MarketError
            result = list_offers(str(workdir), status=status, limit=limit, player_id=filter_player_id)
            handler._send_json(200, {"ok": True, "offers": result, "status": status, "limit": limit})
            return True
        except MarketError as e:
            meta = e.meta if hasattr(e, "meta") and e.meta else None
            handler._send_json(400, {"error": e.code, "detail": e.detail, "meta": meta})
            return True
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            handler._send_json(500, {"error": "market_internal", "detail": str(e)})
        return True

    if path == "/api/game/market/accept_offer":
        q = parse_qs(u.query or "")
        p = (q.get("player_id") or [""])[0]
        player_id = str(p or "").strip()
        if not player_id:
            handler._send_json(400, {"error": "missing_player_id"})
            return True
        workdir = handler._resolve_workdir(u, player_id=player_id)
        try:
            body = handler._read_json_body()
            offer_id = body.get("offer_id") if isinstance(body, dict) else None
            if not offer_id:
                handler._send_json(400, {"error": "missing_offer_id"})
                return True
            client_request_id = body.get("client_request_id") if isinstance(body, dict) else None
            from game.mvp.market import accept_offer, MarketError
            from game.mvp.market_explain import explain_market_error, explain_market_trade_result
            result = accept_offer(
                str(workdir),
                player_id=player_id,
                offer_id=str(offer_id),
                client_tx_id=str(client_request_id) if client_request_id else None,
            )
            if isinstance(result, dict) and result.get("ok"):
                try:
                    result["explain"] = explain_market_trade_result(result)
                except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError,
                        UnicodeDecodeError, AssertionError):
                    pass
            handler._send_json(200, result)
        except MarketError as e:
            explain = None
            try:
                meta = e.meta if hasattr(e, "meta") and e.meta else {}
                explain = explain_market_error(e.code, e.detail, meta)
            except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError,
                    UnicodeDecodeError, AssertionError):
                pass
            meta = e.meta if hasattr(e, "meta") and e.meta else None
            error_response = {"error": e.code, "detail": e.detail, "meta": meta}
            if explain:
                error_response["explain"] = explain
            handler._send_json(400, error_response)
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            handler._send_json(500, {"error": "market_internal", "detail": str(e)})
        return True

    return False
