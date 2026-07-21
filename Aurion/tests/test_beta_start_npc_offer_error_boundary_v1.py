"""Seeding the NPC trader offer must never be able to kill a player's POST.

The outage: on a long-running world the NPC trader accumulated its cap of open
market offers, so ensure_npc_trader_offer -> create_offer raised
MarketError("offer_cap_reached") on EVERY beta/start. MarketError subclasses
Exception directly (not OSError/ValueError), so the do_POST handler's narrow
except tuple let it escape and took the whole request down.

Two guards:
  1. MarketError really is a bare Exception subclass (so a narrow tuple misses it).
  2. the beta/start NPC-offer seeding block catches MarketError, so this
     non-essential housekeeping can only be logged and swallowed, never fatal.
Static + import contracts.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]


def test_market_error_is_bare_exception_subclass():
    from game.mvp.market import MarketError

    # It is NOT an OSError/ValueError/TypeError/KeyError — a handler that lists only
    # those will not catch it. This is why the outage happened.
    assert issubclass(MarketError, Exception)
    assert not issubclass(MarketError, (OSError, ValueError, TypeError, KeyError))


def test_beta_start_npc_offer_seeding_catches_market_error():
    src = (ROOT / "clients" / "game_api" / "service.py").read_text(encoding="utf-8")
    # locate the try block that seeds the NPC trader offer via its warn tag
    idx = src.index("beta_start_npc_offer_failed")
    window = src[idx - 900 : idx]
    assert "ensure_npc_trader_offer(" in window, "anchored on the wrong block"
    # the except clause guarding that seeding must include MarketError
    except_match = re.search(r"except \(([^)]*)\) as e:\s*\n\s*ops_warn\(\"beta_start_npc_offer_failed\"", src)
    assert except_match, "could not find the beta_start_npc_offer_failed except clause"
    caught = except_match.group(1)
    assert "MarketError" in caught, (
        "the NPC-offer seeding must catch MarketError, or offer_cap_reached kills beta/start again"
    )
