from pathlib import Path
import json

from game.mvp.market import accept_offer, create_offer, MarketError


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _mk_workdir(tmp_path: Path) -> str:
    wd = tmp_path / "wd"
    wd.mkdir()
    _write(wd / "world.json", {"schema": "world_v0", "tick": 100, "params": {"resource_cap": 1000}})
    _write(wd / "players.json", {"schema": "players_v0", "players": {"p_seller": {"village_id": "v_s"}, "p_buyer": {"village_id": "v_b"}, "p_other": {"village_id": "v_o"}}})
    _write(wd / "villages.json", {
        "schema": "villages_v0",
        "villages": {
            "v_s": {"owner_id": "p_seller", "buildings": {"market": 1}, "resources": {"wood": 500, "clay": 0, "iron": 0, "food": 0}},
            "v_b": {"owner_id": "p_buyer", "buildings": {"market": 1}, "resources": {"wood": 0, "clay": 500, "iron": 0, "food": 0}},
            "v_o": {"owner_id": "p_other", "buildings": {"market": 1}, "resources": {"wood": 0, "clay": 500, "iron": 0, "food": 0}},
        },
    })
    return str(wd)


def test_offer_locked_meta_contains_fields(tmp_path: Path):
    wd = _mk_workdir(tmp_path)
    created = create_offer(wd, player_id="p_seller", give={"wood": 100}, get={"clay": 60}, max_offers_per_player=10)
    oid = created["offer_id"]

    # lock by other player (creates LOCKED state)
    res1 = accept_offer(wd, player_id="p_other", offer_id=oid, client_tx_id="tx_lock")
    assert res1.get("ok") is True

    # seller creates a second offer to test LOCKED without consuming? Actually first is TAKEN.
    # Create new offer and lock it without completing swap by simulating lock directly.
    created2 = create_offer(wd, player_id="p_seller", give={"wood": 50}, get={"clay": 30}, max_offers_per_player=10)
    oid2 = created2["offer_id"]

    # manually set LOCKED status to simulate concurrent accept before commit
    mpath = Path(wd) / "market.json"
    doc = json.loads(mpath.read_text(encoding="utf-8"))
    doc["offers"][oid2]["status"] = "LOCKED"
    doc["offers"][oid2]["locked_by"] = "p_other"
    doc["offers"][oid2]["locked_tick"] = 100
    mpath.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    try:
        accept_offer(wd, player_id="p_buyer", offer_id=oid2, client_tx_id="tx_try")
        assert False, "expected MarketError"
    except MarketError as e:
        assert e.code == "offer_locked"
        assert isinstance(e.meta, dict)
        assert e.meta.get("locked_by") == "p_other"
        assert int(e.meta.get("locked_tick") or 0) == 100
        assert int(e.meta.get("stale_after_tick") or 0) >= 100
