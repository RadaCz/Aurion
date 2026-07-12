"""Village Depth Wave 1, Task 5 (owner-approved 2026-07-12): trade requires
a built Marketplace (level >= 1). The world-wide kill-switch
(_assert_market_not_disabled -> market_disabled.json) stays untouched --
this is a SEPARATE, per-player gate sitting next to it, not a replacement.

Scope traced before writing anything: exactly two market.py functions are
real player trade ACTIONS (create_offer, accept_offer); list_offers
(browsing) and the two tick-level jobs (reconcile_trade_journal,
process_trade_jobs) are deliberately left ungated -- a player without a
Marketplace can still see the market, just not trade in it, matching the
owner's "bez budovy -> Build Marketplace first + CTA" (a UI framing, not a
total lockout of the read path).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.market import MarketError, accept_offer, create_offer, list_offers

pytestmark = [pytest.mark.product]


def _write_json(p: Path, obj) -> None:
    p.write_text(json.dumps(obj), encoding="utf-8")


def _seed_workdir(tmp_path: Path, *, seller_market_lvl: int, buyer_market_lvl: int) -> Path:
    wd = tmp_path / "w"
    wd.mkdir()
    _write_json(wd / "world.json", {"tick": 5, "params": {}})
    _write_json(wd / "players.json", {"players": {
        "seller": {"village_id": "v_seller"},
        "buyer": {"village_id": "v_buyer"},
    }})
    _write_json(wd / "villages.json", {"villages": {
        "v_seller": {"owner_id": "seller", "x": 0, "y": 0,
                     "buildings": {"market": seller_market_lvl},
                     "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100}},
        "v_buyer": {"owner_id": "buyer", "x": 1, "y": 0,
                    "buildings": {"market": buyer_market_lvl},
                    "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100}},
    }})
    return wd


def test_create_offer_rejected_without_marketplace(tmp_path):
    wd = _seed_workdir(tmp_path, seller_market_lvl=0, buyer_market_lvl=1)
    with pytest.raises(MarketError) as exc:
        create_offer(str(wd), player_id="seller", give={"wood": 10}, get={"clay": 10})
    assert exc.value.code == "market_building_required"


def test_create_offer_allowed_with_marketplace(tmp_path):
    wd = _seed_workdir(tmp_path, seller_market_lvl=1, buyer_market_lvl=1)
    out = create_offer(str(wd), player_id="seller", give={"wood": 10}, get={"clay": 10})
    assert out.get("offer_id") or out.get("ok") is not False


def test_accept_offer_rejected_without_marketplace(tmp_path):
    wd = _seed_workdir(tmp_path, seller_market_lvl=1, buyer_market_lvl=0)
    out = create_offer(str(wd), player_id="seller", give={"wood": 10}, get={"clay": 10})
    oid = out.get("offer_id") or out.get("id")
    assert oid, f"expected an offer id in {out}"
    with pytest.raises(MarketError) as exc:
        accept_offer(str(wd), player_id="buyer", offer_id=str(oid))
    assert exc.value.code == "market_building_required"


def test_list_offers_does_not_require_marketplace(tmp_path):
    """Browsing the market must stay open even without the building --
    only creating/accepting trades is gated."""
    wd = _seed_workdir(tmp_path, seller_market_lvl=1, buyer_market_lvl=0)
    create_offer(str(wd), player_id="seller", give={"wood": 10}, get={"clay": 10})
    out = list_offers(str(wd), player_id="buyer")
    assert isinstance(out, list)
