from __future__ import annotations

from pathlib import Path
import json

from game.mvp.market import MarketError, create_offer, accept_offer


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _mk_workdir(
    tmp_path: Path,
    *,
    e_enabled: bool,
    cross_region_fee_bp: int,
    block_wash: bool,
    max_offer_units: int,
) -> str:
    wd = tmp_path / "wd_e"
    wd.mkdir()

    # World: enable Sprint E behavior changes explicitly.
    _write(wd / "world.json", {
        "schema": "world_v0",
        "tick": 100,
        "params": {
            "resource_cap": 1000,
            "market_e_enabled": bool(e_enabled),
        },
        "stats": {},
    })

    # Config: market knobs.
    _write(wd / "world_config.json", {
        "schema": "world_config_v1",
        "profile": "custom",
        "market": {
            "lock_ttl_ticks": 30,
            "max_offers_per_player": 10,
            "offer_ttl_ticks": 200,
            "listing_fee": {},
            "accept_fee": {"food": 10},
            "trade_travel_base_ticks": 0,
            "trade_travel_ticks_per_tile": 0,
            "fail_closed_journal": False,
            "region_size": 10,
            "cross_region_fee_bp": int(cross_region_fee_bp),
            "block_wash": bool(block_wash),
            "wash_window_ticks": 50,
        },
        "metrics": {"day_len": 1000},
    })

    # Economy caps
    _write(wd / "economy_state.json", {
        "schema": "economy_state_v1",
        "caps": {
            "max_offer_volume_units": int(max_offer_units),
            "max_daily_volume_units": 0,
            "max_daily_accepts": 0,
        },
        "fees": {},
    })

    _write(wd / "players.json", {
        "schema": "players_v0",
        "players": {
            "p_seller": {"village_id": "v_s"},
            "p_buyer": {"village_id": "v_b"},
        }
    })

    # Place villages in different regions when needed.
    _write(wd / "villages.json", {
        "schema": "villages_v0",
        "villages": {
            "v_s": {"owner_id": "p_seller", "x": 0, "y": 0, "buildings": {"market": 1}, "resources": {"wood": 500, "clay": 0, "iron": 0, "food": 0}},
            "v_b": {"owner_id": "p_buyer", "x": 11, "y": 0, "buildings": {"market": 1}, "resources": {"wood": 0, "clay": 500, "iron": 0, "food": 200}},
        },
    })

    return str(wd)


def test_market_e_cross_region_fee_scales_accept_fee_when_enabled(tmp_path: Path) -> None:
    wd = _mk_workdir(tmp_path, e_enabled=True, cross_region_fee_bp=2000, block_wash=False, max_offer_units=0)
    created = create_offer(wd, player_id="p_seller", give={"wood": 100}, get={"clay": 60})
    oid = created["offer_id"]

    # accept_fee base is 10 food; cross_region_fee_bp=2000 => fee scaled by 1.2 => 12
    res = accept_offer(wd, player_id="p_buyer", offer_id=oid)
    assert res["ok"] is True

    villages = json.loads((Path(wd) / "villages.json").read_text(encoding="utf-8"))
    b_food = int(villages["villages"]["v_b"]["resources"]["food"])
    assert b_food == 200 - 12

    world = json.loads((Path(wd) / "world.json").read_text(encoding="utf-8"))
    st = world.get("stats") or {}
    assert int(st.get("market_cross_region_fee_total") or 0) == 2


def test_market_e_offer_volume_cap_blocks_large_offer(tmp_path: Path) -> None:
    wd = _mk_workdir(tmp_path, e_enabled=True, cross_region_fee_bp=0, block_wash=False, max_offer_units=50)
    try:
        create_offer(wd, player_id="p_seller", give={"wood": 30}, get={"clay": 30})
        raise AssertionError("expected offer_volume_cap")
    except MarketError as e:
        # MarketError derives from Exception; check string contains code
        assert "offer_volume_cap" in str(e)


def test_market_e_wash_trade_blocked_when_enabled(tmp_path: Path) -> None:
    wd = _mk_workdir(tmp_path, e_enabled=True, cross_region_fee_bp=0, block_wash=True, max_offer_units=0)

    # First trade OK
    created1 = create_offer(wd, player_id="p_seller", give={"wood": 10}, get={"clay": 5})
    accept_offer(wd, player_id="p_buyer", offer_id=created1["offer_id"])

    # Second trade between same pair within window should be blocked
    created2 = create_offer(wd, player_id="p_seller", give={"wood": 10}, get={"clay": 5})
    try:
        accept_offer(wd, player_id="p_buyer", offer_id=created2["offer_id"])
        raise AssertionError("expected wash_trade_blocked")
    except MarketError as e:
        assert "wash_trade_blocked" in str(e)
