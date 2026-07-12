"""E2E test for alliances + market (KROK 4 verification).

Deterministic, file-based test without server.
"""

from __future__ import annotations

import pytest
pytestmark = [pytest.mark.e2e]

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick

@pytest.fixture
def workdir(tmp_path):
    """Deterministic workdir for test."""
    wd = tmp_path / "test_market_alliance_e2e"
    wd.mkdir(parents=True, exist_ok=True)
    return wd

def test_alliance_and_market_e2e(workdir):
    """E2E test: 2 players, alliance create+join, market offer+accept."""
    contract_path = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"

    # Initialize world
    init_workdir(str(workdir), seed=42, season_length_ticks=1000)
    world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
    tick = int(world.get("tick") or 0)

    p1 = "test_player_1"
    p2 = "test_player_2"

    # Register p1
    reg1 = write_command(
        str(workdir),
        p1,
        "REGISTER",
        {"nickname": "Player1", "village_name": "Village1", "x": 10, "y": 10},
        client_request_id=f"test_reg1_{tick}",
        tick=tick,
    )
    assert reg1.get("status") == "ok", f"REGISTER p1 failed: {reg1}"

    # Register p2
    reg2 = write_command(
        str(workdir),
        p2,
        "REGISTER",
        {"nickname": "Player2", "village_name": "Village2", "x": 12, "y": 12},
        client_request_id=f"test_reg2_{tick}",
        tick=tick,
    )
    assert reg2.get("status") == "ok", f"REGISTER p2 failed: {reg2}"

    # Apply REGISTER commands
    run_tick(str(workdir), contract_path=str(contract_path))
    tick += 1

    # Verify players and villages exist
    players = json.loads((workdir / "players.json").read_text(encoding="utf-8"))
    assert p1 in (players.get("players") or {}), "p1 not found"
    assert p2 in (players.get("players") or {}), "p2 not found"

    villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    v1_id = None
    v2_id = None
    for vid, v in (villages.get("villages") or {}).items():
        if isinstance(v, dict):
            owner = str(v.get("owner_id") or "")
            if owner == p1:
                v1_id = str(vid)
            elif owner == p2:
                v2_id = str(vid)
    assert v1_id, "v1 not found"
    assert v2_id, "v2 not found"

    # Give p1 resources for market offer; both villages need a Marketplace
    # to trade (Village Depth Wave 1, 2026-07-12).
    v1 = (villages.get("villages") or {}).get(v1_id)
    if isinstance(v1, dict):
        res = v1.get("resources") or {}
        res["wood"] = 100
        res["clay"] = 50
        v1["resources"] = res
        v1.setdefault("buildings", {})["market"] = 1
        villages["villages"][v1_id] = v1
    v2 = (villages.get("villages") or {}).get(v2_id)
    if isinstance(v2, dict):
        v2.setdefault("buildings", {})["market"] = 1
        villages["villages"][v2_id] = v2
    (workdir / "villages.json").write_text(
        json.dumps(villages, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    # Run ticks to accumulate resources
    for i in range(5):
        run_tick(str(workdir), contract_path=str(contract_path))
        tick += 1

    # p1 creates alliance
    from game.mvp.alliances import create_alliance, load_alliances

    create_result = create_alliance(str(workdir), player_id=p1, tag="TEST", name="Test Alliance")
    assert create_result.get("ok") is True, f"create_alliance failed: {create_result}"

    alliances = load_alliances(str(workdir))
    assert "TEST" in (alliances.get("alliances") or {}), "alliance TEST not found"
    assert (alliances.get("member_of") or {}).get(p1) == "TEST", "p1 not in TEST"

    # p2 joins alliance
    from game.mvp.alliances import join_alliance

    join_result = join_alliance(str(workdir), player_id=p2, tag="TEST")
    assert join_result.get("ok") is True, f"join_alliance failed: {join_result}"

    alliances = load_alliances(str(workdir))
    assert (alliances.get("member_of") or {}).get(p2) == "TEST", "p2 not in TEST"
    test_alliance = (alliances.get("alliances") or {}).get("TEST")
    assert isinstance(test_alliance, dict), "TEST alliance not found"
    members = test_alliance.get("members") or []
    assert p1 in members, "p1 not in members"
    assert p2 in members, "p2 not in members"

    # p2 leaves alliance
    from game.mvp.alliances import leave_alliance

    leave_result = leave_alliance(str(workdir), player_id=p2)
    assert leave_result.get("ok") is True, f"leave_alliance failed: {leave_result}"

    alliances_after_leave = load_alliances(str(workdir))
    assert (alliances_after_leave.get("member_of") or {}).get(p2) is None, "p2 still in alliance after leave"
    test_alliance_after = (alliances_after_leave.get("alliances") or {}).get("TEST")
    assert isinstance(test_alliance_after, dict), "TEST alliance not found after leave"
    members_after = test_alliance_after.get("members") or []
    assert p1 in members_after, "p1 not in members after p2 leave"
    assert p2 not in members_after, "p2 still in members after leave"

    # p1 creates market offer
    from game.mvp.market import create_offer, list_offers

    offer_result = create_offer(
        str(workdir),
        player_id=p1,
        give={"wood": 50},
        get={"clay": 30},
    )
    assert offer_result.get("ok") is True, f"create_offer failed: {offer_result}"
    offer_id = offer_result.get("offer_id")
    assert offer_id, "offer_id missing"

    # Verify offer exists
    offers = list_offers(str(workdir), status="OPEN")
    assert any(o.get("offer_id") == offer_id for o in offers), "offer not in list"

    # Deterministic ordering test: call list_offers twice, should be identical
    offers1 = list_offers(str(workdir), status="OPEN")
    offers2 = list_offers(str(workdir), status="OPEN")
    assert offers1 == offers2, "list_offers not deterministic (order changed)"

    # Get initial resources
    villages_before = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    v1_before = (villages_before.get("villages") or {}).get(v1_id) or {}
    v2_before = (villages_before.get("villages") or {}).get(v2_id) or {}
    res1_before = (v1_before.get("resources") or {}).copy()
    res2_before = (v2_before.get("resources") or {}).copy()

    # p2 accepts offer
    from game.mvp.market import accept_offer

    client_request_id = f"test_accept_{offer_id}"
    accept_result = accept_offer(str(workdir), player_id=p2, offer_id=offer_id, client_tx_id=client_request_id)
    assert accept_result.get("ok") is True, f"accept_offer failed: {accept_result}"

    # Get resources after first accept
    villages_after_first = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    v1_after_first = (villages_after_first.get("villages") or {}).get(v1_id) or {}
    v2_after_first = (villages_after_first.get("villages") or {}).get(v2_id) or {}
    res1_after_first = (v1_after_first.get("resources") or {}).copy()
    res2_after_first = (v2_after_first.get("resources") or {}).copy()

    # Idempotency test: accept again with same client_request_id
    accept_result2 = accept_offer(str(workdir), player_id=p2, offer_id=offer_id, client_tx_id=client_request_id)
    assert accept_result2.get("ok") is True, f"idempotent accept_offer failed: {accept_result2}"
    assert accept_result2.get("idempotent") is True, "idempotent flag missing"

    # Verify resources didn't change after second accept
    villages_after_second = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    v1_after_second = (villages_after_second.get("villages") or {}).get(v1_id) or {}
    v2_after_second = (villages_after_second.get("villages") or {}).get(v2_id) or {}
    res1_after_second = (v1_after_second.get("resources") or {}).copy()
    res2_after_second = (v2_after_second.get("resources") or {}).copy()

    # Resources should be identical (idempotency)
    assert res1_after_first == res1_after_second, "p1 resources changed on idempotent accept"
    assert res2_after_first == res2_after_second, "p2 resources changed on idempotent accept"

    # Run ticks to process trade
    for i in range(10):
        run_tick(str(workdir), contract_path=str(contract_path))
        tick += 1

    # Verify market.json status changed
    market = json.loads((workdir / "market.json").read_text(encoding="utf-8"))
    offers_dict = market.get("offers") or {}
    offer_after = offers_dict.get(offer_id)
    assert offer_after, "offer not found in market.json"
    status_after = offer_after.get("status")
    assert status_after in ("ACCEPTED", "LOCKED", "TAKEN"), f"offer status not ACCEPTED/LOCKED/TAKEN: {status_after}"

    # Verify resources changed
    villages_after = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    v1_after = (villages_after.get("villages") or {}).get(v1_id) or {}
    v2_after = (villages_after.get("villages") or {}).get(v2_id) or {}
    res1_after = (v1_after.get("resources") or {}).copy()
    res2_after = (v2_after.get("resources") or {}).copy()

    # p1 should have less wood, more clay
    wood1_before = int(res1_before.get("wood") or 0)
    wood1_after = int(res1_after.get("wood") or 0)
    clay1_before = int(res1_before.get("clay") or 0)
    clay1_after = int(res1_after.get("clay") or 0)

    # p2 should have more wood, less clay
    wood2_before = int(res2_before.get("wood") or 0)
    wood2_after = int(res2_after.get("wood") or 0)
    clay2_before = int(res2_before.get("clay") or 0)
    clay2_after = int(res2_after.get("clay") or 0)

    # Verify trade happened (resources changed in expected direction)
    # Note: exact amounts depend on fees, but direction should be clear
    assert wood1_after < wood1_before or clay1_after > clay1_before, "p1 resources didn't change as expected"
    assert wood2_after > wood2_before or clay2_after < clay2_before, "p2 resources didn't change as expected"

    # Verify trade event exists (best-effort: event may be in trade_events.jsonl or events.jsonl)
    trade_events_path = workdir / "trade_events.jsonl"
    events_path = workdir / "events.jsonl"
    found_trade_event = False
    for path in [trade_events_path, events_path]:
        if path.exists():
            events = []
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    try:
                        events.append(json.loads(line))
                    except (json.JSONDecodeError, ValueError, TypeError):
                        continue
            if any(
                (e.get("event_type") == "trade_accepted" 
                 or e.get("type") in ("trade_accepted", "TRADE_ACCEPT_REQUEST", "TRADE_ACCEPT_COMMIT"))
                and (e.get("offer_id") == offer_id or str(offer_id) in str(e))
                for e in events
            ):
                found_trade_event = True
                break
    # Trade event verification: if trade_events.jsonl exists, it should contain trade event
    # (events.jsonl may or may not have it, depending on implementation)
    if trade_events_path.exists():
        assert found_trade_event, f"trade event not found in trade_events.jsonl for offer_id={offer_id}"

        # Verify alliance membership: p1 still in, p2 left
        alliances_final = load_alliances(str(workdir))
        assert (alliances_final.get("member_of") or {}).get(p1) == "TEST", "p1 lost alliance membership"
        assert (alliances_final.get("member_of") or {}).get(p2) is None, "p2 should not be in alliance after leave"
