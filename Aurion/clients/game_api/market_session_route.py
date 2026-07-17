"""Session-scoped market POST routes (create/accept) — extracted from service.py (Phase G)."""

from __future__ import annotations

import json
from typing import Any


def handle_market_session_post(handler: Any, path: str) -> bool:
    """Handle POST /api/game/market/{create,accept}. Returns True if handled."""
    from clients.game_api.service import _rate_limit_window, ops_warn

    if path == "/api/game/market/create":
        body = handler._read_json_body()
        player_id = str((body or {}).get("player_id") or "").strip()
        if handler._reject_bad_origin_for_write():
            return True
        if not handler._require_session_for_write(player_id):
            handler._send_json(403, {"error": "unauthorized"})
            return True
        try:
            ip = str(handler.client_address[0] or "")
        except (OSError, UnicodeDecodeError, ValueError):
            ip = "ip"
        rl_ip = _rate_limit_window(f"ipw:{ip}", limit=120, window_seconds=60)
        if rl_ip:
            handler._send_json(200, {
                "ok": True,
                "skipped": True,
                "code": "ONB_RATE_LIMIT_IP",
                "note": "Onboarding advance IP throttled; try again shortly.",
                "applied": [],
            })
            return True
        give = (body or {}).get("give")
        get = (body or {}).get("get")
        from game.mvp.market import create_offer, MarketError
        try:
            res = create_offer(handler._get_workdir(), player_id=player_id, give=give, get=get,
                               max_offers_per_player=10)
        except MarketError as e:
            handler._send_json(400, {"error": e.code, "detail": str(e),
                                       "meta": (e.meta if hasattr(e, "meta") else None)})
            return True
        handler._send_json(200, res)
        return True

    if path == "/api/game/market/accept":
        body = handler._read_json_body()
        player_id = str((body or {}).get("player_id") or "").strip()
        if handler._reject_bad_origin_for_write():
            return True
        if not handler._require_session_for_write(player_id):
            handler._send_json(403, {"error": "unauthorized"})
            return True
        try:
            ip = str(handler.client_address[0] or "")
        except (OSError, UnicodeDecodeError, ValueError):
            ip = "ip"
        rl_ip = _rate_limit_window(f"ipw:{ip}", limit=120, window_seconds=60)
        if rl_ip:
            handler._send_json(200, {
                "ok": True,
                "skipped": True,
                "code": "ONB_RATE_LIMIT_IP",
                "note": "Onboarding advance IP throttled; try again shortly.",
                "applied": [],
            })
            return True
        offer_id = str((body or {}).get("offer_id") or "").strip()
        from game.mvp.market import accept_offer, MarketError
        from game.mvp.market_explain import explain_market_error, explain_market_trade_result
        # The play client's apiPost injects client_request_id (not
        # client_tx_id) — honor it so a retried accept replays instead of
        # erroring on the already-taken offer (CONTRACT art.9, 2026-07-17).
        client_tx_id = (str((body or {}).get("client_tx_id") or "").strip()
                        or str((body or {}).get("client_request_id") or "").strip() or None)
        try:
            res = accept_offer(handler._get_workdir(), player_id=player_id, offer_id=offer_id,
                               client_tx_id=client_tx_id)
            if isinstance(res, dict) and res.get("ok"):
                try:
                    res["explain"] = explain_market_trade_result(res)
                except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError,
                        UnicodeDecodeError, AssertionError):
                    pass
        except MarketError as e:
            explain = None
            try:
                explain = explain_market_error(e.code, str(e), (e.meta if hasattr(e, "meta") else None) or {})
            except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError,
                    UnicodeDecodeError, AssertionError):
                pass
            error_response = {"error": e.code, "detail": str(e), "meta": (e.meta if hasattr(e, "meta") else None)}
            if explain:
                error_response["explain"] = explain
            handler._send_json(400, error_response)
            return True
        if isinstance(res, dict) and res.get("ok"):
            try:
                buyer = res.get("buyer") if isinstance(res.get("buyer"), dict) else {}
                seller = res.get("seller") if isinstance(res.get("seller"), dict) else {}
                res["before"] = {"acceptor": buyer.get("before"), "creator": seller.get("before")}
                res["after"] = {"acceptor": buyer.get("after"), "creator": seller.get("after")}
            except (OSError, UnicodeDecodeError, ValueError) as e:
                ops_warn("market_accept_balance_load_failed", str(e))
        handler._send_json(200, res)
        return True

    return False
