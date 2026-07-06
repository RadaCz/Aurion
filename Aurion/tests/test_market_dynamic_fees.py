from __future__ import annotations

from game.mvp.economy_governor import govern


def test_fees_dynamic_under_spam() -> None:
    world = {}
    villages = {"villages": {}}
    market = {"offers": {"o1": {"creator_id": "p1", "status": "OPEN"}, "o2": {"creator_id": "p1", "status": "OPEN"}}}
    ledger = {"heroes": []}
    ruleset = {"economy_state": {"caps": {"max_offers_per_player": 1}, "fees": {"market_listing_fee": {}}}}
    mutations, _ = govern(world, villages, market, ledger, tick=1, ruleset=ruleset)
    st = mutations.get("economy_state")
    fees = (st.get("fees") or {}).get("market_listing_fee") if isinstance(st, dict) else {}
    assert int(fees.get("wood", 0) or 0) >= 1
