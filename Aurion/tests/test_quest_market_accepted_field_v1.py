"""MARKET_ACCEPTED quest progress reads a field the market never writes.

game/mvp/quests_v1.py's `_market_counts()` counted a player's accepted
trades via `off.get("taker_id")` — but game/mvp/market.py (the only real
producer of offer records) never sets that key. Every place an offer is
marked "TAKEN" (accept_offer's reconcile path and its direct-accept path,
market.py lines ~863, ~1372, ~1384-1385) writes the buyer id under
`taken_by`; market.py's own internal reads (line ~1029) also use
`taken_by`. `taker_id` appears nowhere else in the codebase.

Effect: `market_accepted` is always 0 for every player, in every world, no
matter how many trades they actually accept — so the `t2_accept_market_offer`
quest (tutorial_questline_v2.json, reward 40 food + 40 iron) and the
open_beta/vs1 questlines' equivalent MARKET_ACCEPTED conditions can never
complete. The trade itself executes correctly (resources move); only the
quest tracker is blind to it.

Found via a "load-bearing function wired into the real UI/API, zero test
coverage" sweep — the two existing call sites in tests/*.py both bypass
_market_counts entirely by hardcoding market_accepted=0.
"""

from __future__ import annotations

import json
from pathlib import Path

from game.mvp.market import create_offer, accept_offer
from game.mvp.quests_v1 import _market_counts, compute_player_quests


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_market_counts_reads_the_real_taken_by_field():
    # Shape exactly as game/mvp/market.py actually writes it (taken_by,
    # not taker_id).
    market_doc = {
        "schema": "market_v0",
        "offers": {
            "offer_1": {
                "creator_id": "p_seller",
                "taken_by": "p_buyer",
                "status": "TAKEN",
            }
        },
    }
    counts = _market_counts(market_doc, player_id="p_buyer")
    assert counts["market_accepted"] == 1, (
        f"expected 1 accepted trade for p_buyer, got {counts}; "
        "_market_counts must read off['taken_by'], not off['taker_id'] "
        "(a key market.py never sets)"
    )


def test_market_counts_does_not_credit_the_seller_as_accepter():
    market_doc = {
        "schema": "market_v0",
        "offers": {
            "offer_1": {
                "creator_id": "p_seller",
                "taken_by": "p_buyer",
                "status": "TAKEN",
            }
        },
    }
    counts = _market_counts(market_doc, player_id="p_seller")
    assert counts["market_created"] == 1
    assert counts["market_accepted"] == 0


def test_accept_market_offer_quest_completes_after_a_real_trade(tmp_path: Path):
    wd = tmp_path / "wd"
    wd.mkdir()
    _write(wd / "world.json", {"schema": "world_v0", "tick": 100})
    _write(wd / "players.json", {
        "schema": "players_v0",
        "players": {"p_seller": {"village_id": "v_s"}, "p_buyer": {"village_id": "v_b"}},
    })
    _write(wd / "villages.json", {
        "schema": "villages_v0",
        "villages": {
            "v_s": {"owner_id": "p_seller", "buildings": {"market": 1}, "resources": {"wood": 50, "clay": 0, "iron": 0, "food": 0}},
            "v_b": {"owner_id": "p_buyer", "buildings": {"market": 1}, "resources": {"wood": 0, "clay": 50, "iron": 0, "food": 0}},
        },
    })

    created = create_offer(str(wd), player_id="p_seller", give={"wood": 10}, get={"clay": 6})
    accept_offer(str(wd), player_id="p_buyer", offer_id=created["offer_id"])

    res = compute_player_quests(str(wd), player_id="p_buyer", questline="tutorial_v2")
    assert res["progress"]["market_accepted"] >= 1, (
        f"expected market_accepted >= 1 after a real accepted trade, got "
        f"progress={res['progress']}"
    )
    accept_quest = next(q for q in res["quests"] if q["id"] == "t2_accept_market_offer")
    assert accept_quest["done"] is True, (
        "t2_accept_market_offer must be marked done after the buyer "
        f"actually accepted a trade; quest={accept_quest}"
    )
