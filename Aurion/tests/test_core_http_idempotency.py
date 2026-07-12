"""Test idempotency for mutating HTTP endpoints (KROK 15).

Ensures that duplicate requests with same client_request_id don't mutate truth files.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.alliances import create_alliance, join_alliance, leave_alliance, load_alliances
from game.mvp.market import create_offer, accept_offer
from game.mvp.tick_runner import init_workdir


@pytest.fixture
def workdir(tmp_path):
    """Deterministic workdir for test."""
    wd = tmp_path / "test_idempotency"
    wd.mkdir(parents=True, exist_ok=True)
    return wd


def test_alliance_create_idempotency(workdir):
    """Test that create_alliance is idempotent."""
    init_workdir(str(workdir), seed=42, season_length_ticks=1000)

    p1 = "test_player_idemp_1"
    client_request_id = "test_create_alliance_001"

    # First call
    result1 = create_alliance(str(workdir), player_id=p1, tag="IDEM", name="Idempotent Alliance", client_request_id=client_request_id)
    assert result1.get("ok") is True, f"create_alliance failed: {result1}"

    # Get state after first call
    alliances1 = load_alliances(str(workdir))
    tag1 = (alliances1.get("member_of") or {}).get(p1)

    # Second call with same client_request_id
    result2 = create_alliance(str(workdir), player_id=p1, tag="IDEM", name="Idempotent Alliance", client_request_id=client_request_id)
    assert result2.get("ok") is True, f"idempotent create_alliance failed: {result2}"
    assert result2.get("idempotent") is True, "idempotent flag missing"

    # Get state after second call
    alliances2 = load_alliances(str(workdir))
    tag2 = (alliances2.get("member_of") or {}).get(p1)

    # State should be identical
    assert tag1 == tag2, "alliance state changed on idempotent call"
    assert tag1 == "IDEM", "alliance tag mismatch"


def test_alliance_join_idempotency(workdir):
    """Test that join_alliance is idempotent."""
    init_workdir(str(workdir), seed=42, season_length_ticks=1000)

    p1 = "test_player_idemp_1"
    p2 = "test_player_idemp_2"
    client_request_id = "test_join_alliance_001"

    # Create alliance
    create_alliance(str(workdir), player_id=p1, tag="IDEM", name="Idempotent Alliance")

    # First join
    result1 = join_alliance(str(workdir), player_id=p2, tag="IDEM", client_request_id=client_request_id)
    assert result1.get("ok") is True, f"join_alliance failed: {result1}"

    # Get state after first call
    alliances1 = load_alliances(str(workdir))
    members1 = ((alliances1.get("alliances") or {}).get("IDEM") or {}).get("members") or []

    # Second join with same client_request_id
    result2 = join_alliance(str(workdir), player_id=p2, tag="IDEM", client_request_id=client_request_id)
    assert result2.get("ok") is True, f"idempotent join_alliance failed: {result2}"
    assert result2.get("idempotent") is True, "idempotent flag missing"

    # Get state after second call
    alliances2 = load_alliances(str(workdir))
    members2 = ((alliances2.get("alliances") or {}).get("IDEM") or {}).get("members") or []

    # State should be identical
    assert sorted(members1) == sorted(members2), "alliance members changed on idempotent call"
    assert p2 in members1, "p2 not in members after first join"


def test_alliance_leave_idempotency(workdir):
    """Test that leave_alliance is idempotent."""
    init_workdir(str(workdir), seed=42, season_length_ticks=1000)

    p1 = "test_player_idemp_1"
    p2 = "test_player_idemp_2"
    client_request_id = "test_leave_alliance_001"

    # Create alliance and join
    create_alliance(str(workdir), player_id=p1, tag="IDEM", name="Idempotent Alliance")
    join_alliance(str(workdir), player_id=p2, tag="IDEM")

    # First leave
    result1 = leave_alliance(str(workdir), player_id=p2, client_request_id=client_request_id)
    assert result1.get("ok") is True, f"leave_alliance failed: {result1}"

    # Get state after first call
    alliances1 = load_alliances(str(workdir))
    member_of1 = (alliances1.get("member_of") or {}).get(p2)

    # Second leave with same client_request_id
    result2 = leave_alliance(str(workdir), player_id=p2, client_request_id=client_request_id)
    assert result2.get("ok") is True, f"idempotent leave_alliance failed: {result2}"
    assert result2.get("idempotent") is True, "idempotent flag missing"

    # Get state after second call
    alliances2 = load_alliances(str(workdir))
    member_of2 = (alliances2.get("member_of") or {}).get(p2)

    # State should be identical
    assert member_of1 == member_of2, "alliance state changed on idempotent call"
    assert member_of1 is None, "p2 still in alliance after leave"


def test_market_create_offer_idempotency(workdir):
    """Test that create_offer is idempotent."""
    from game.client_writer import write_command
    from game.mvp.tick_runner import run_tick

    init_workdir(str(workdir), seed=42, season_length_ticks=1000)

    p1 = "test_player_idemp_1"
    client_request_id = "test_create_offer_001"

    # Register the player for real -- a nonexistent player only "worked"
    # before because this world_config has no listing fee configured, so
    # create_offer's (conditional) village lookup was never exercised; the
    # new unconditional Marketplace gate (Village Depth Wave 1, 2026-07-12)
    # correctly needs a real village to check.
    contract_path = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"
    world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
    tick = int(world.get("tick") or 0)
    write_command(str(workdir), p1, "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 2, "y": 2}, client_request_id=f"reg_{tick}", tick=tick)
    run_tick(str(workdir), contract_path=str(contract_path))

    # Give resources
    villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    v1_id = None
    for vid, v in (villages.get("villages") or {}).items():
        if isinstance(v, dict) and str(v.get("owner_id") or "") == p1:
            v1_id = str(vid)
            break
    if v1_id:
        v1 = (villages.get("villages") or {}).get(v1_id)
        if isinstance(v1, dict):
            res = v1.get("resources") or {}
            res["wood"] = 100
            v1["resources"] = res
            v1.setdefault("buildings", {})["market"] = 1
            villages["villages"][v1_id] = v1
            (workdir / "villages.json").write_text(
                json.dumps(villages, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
            )

    # First create
    result1 = create_offer(str(workdir), player_id=p1, give={"wood": 50}, get={"clay": 30}, client_tx_id=client_request_id)
    assert result1.get("ok") is True, f"create_offer failed: {result1}"
    offer_id1 = result1.get("offer_id")

    # Second create with same client_request_id
    result2 = create_offer(str(workdir), player_id=p1, give={"wood": 50}, get={"clay": 30}, client_tx_id=client_request_id)
    assert result2.get("ok") is True, f"idempotent create_offer failed: {result2}"
    offer_id2 = result2.get("offer_id")

    # Should return same offer_id (idempotent)
    assert offer_id1 == offer_id2, "offer_id changed on idempotent call"


def test_market_accept_offer_idempotency(workdir):
    """Test that accept_offer is idempotent (already tested in test_game_demo_market_alliance_e2e, but verify here too)."""
    from game.client_writer import write_command
    from game.mvp.tick_runner import run_tick

    init_workdir(str(workdir), seed=42, season_length_ticks=1000)

    p1 = "test_player_idemp_1"
    p2 = "test_player_idemp_2"
    client_request_id = "test_accept_offer_001"

    # Register players
    contract_path = Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json"
    world = json.loads((workdir / "world.json").read_text(encoding="utf-8"))
    tick = int(world.get("tick") or 0)

    reg1 = write_command(str(workdir), p1, "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 10, "y": 10}, client_request_id=f"reg1_{tick}", tick=tick)
    reg2 = write_command(str(workdir), p2, "REGISTER", {"nickname": "P2", "village_name": "V2", "x": 12, "y": 12}, client_request_id=f"reg2_{tick}", tick=tick)
    run_tick(str(workdir), contract_path=str(contract_path))
    tick += 1

    # Setup: create alliance, give resources, create offer
    create_alliance(str(workdir), player_id=p1, tag="IDEM", name="Idempotent Alliance")
    join_alliance(str(workdir), player_id=p2, tag="IDEM")

    # Give resources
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
    if v1_id:
        v1 = (villages.get("villages") or {}).get(v1_id)
        if isinstance(v1, dict):
            res = v1.get("resources") or {}
            res["wood"] = 100
            v1["resources"] = res
            v1.setdefault("buildings", {})["market"] = 1
            villages["villages"][v1_id] = v1
    if v2_id:
        v2 = (villages.get("villages") or {}).get(v2_id)
        if isinstance(v2, dict):
            res = v2.get("resources") or {}
            res["clay"] = 50
            v2["resources"] = res
            v2.setdefault("buildings", {})["market"] = 1
            villages["villages"][v2_id] = v2
    (workdir / "villages.json").write_text(
        json.dumps(villages, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    # Create offer
    offer_result = create_offer(str(workdir), player_id=p1, give={"wood": 50}, get={"clay": 30})
    offer_id = offer_result.get("offer_id")

    # Get resources before
    villages_before = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    v2_before = (villages_before.get("villages") or {}).get(v2_id) or {}
    res2_before = (v2_before.get("resources") or {}).copy()

    # First accept
    result1 = accept_offer(str(workdir), player_id=p2, offer_id=offer_id, client_tx_id=client_request_id)
    assert result1.get("ok") is True, f"accept_offer failed: {result1}"

    # Get resources after first accept
    villages_after1 = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    v2_after1 = (villages_after1.get("villages") or {}).get(v2_id) or {}
    res2_after1 = (v2_after1.get("resources") or {}).copy()

    # Second accept with same client_request_id
    result2 = accept_offer(str(workdir), player_id=p2, offer_id=offer_id, client_tx_id=client_request_id)
    assert result2.get("ok") is True, f"idempotent accept_offer failed: {result2}"
    assert result2.get("idempotent") is True, "idempotent flag missing"

    # Get resources after second accept
    villages_after2 = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    v2_after2 = (villages_after2.get("villages") or {}).get(v2_id) or {}
    res2_after2 = (v2_after2.get("resources") or {}).copy()

    # Resources should be identical (idempotent)
    assert res2_after1 == res2_after2, "resources changed on idempotent accept"
