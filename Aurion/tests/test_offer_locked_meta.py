from pathlib import Path
import json
import pytest

from game.mvp.market import accept_offer, create_offer, MarketError


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _mk_workdir(tmp_path: Path) -> str:
    wd = tmp_path / "wd"
    wd.mkdir()
    _write(wd / "world.json", {"schema": "world_v0", "tick": 100, "params": {"resource_cap": 1000}})
    _write(wd / "players.json", {"schema": "players_v0", "players": {"p_seller": {"village_id": "v_s"}, "p_buyer": {"village_id": "v_b"}, "p_other": {"village_id": "v_o"}}})
    _write(
        wd / "villages.json",
        {
            "schema": "villages_v0",
            "villages": {
                "v_s": {"owner_id": "p_seller", "buildings": {"market": 1}, "resources": {"wood": 500, "clay": 0, "iron": 0, "food": 0}},
                "v_b": {"owner_id": "p_buyer", "buildings": {"market": 1}, "resources": {"wood": 0, "clay": 500, "iron": 0, "food": 0}},
                "v_o": {"owner_id": "p_other", "buildings": {"market": 1}, "resources": {"wood": 0, "clay": 500, "iron": 0, "food": 0}},
            },
        },
    )
    return str(wd)


def test_offer_locked_returns_meta(tmp_path: Path):
    wd = _mk_workdir(tmp_path)

    created = create_offer(wd, player_id="p_seller", give={"wood": 100}, get={"clay": 60})
    oid = created["offer_id"]

    # force-lock offer by another player
    mp = Path(wd) / "market.json"
    mdoc = json.loads(mp.read_text(encoding="utf-8"))
    off = mdoc["offers"][oid]
    off["status"] = "LOCKED"
    off["locked_by"] = "p_other"
    off["locked_tick"] = 95
    mp.write_text(json.dumps(mdoc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    with pytest.raises(MarketError) as ei:
        accept_offer(wd, player_id="p_buyer", offer_id=oid, client_tx_id="tx_test")

    e = ei.value
    assert e.code == "offer_locked"
    assert isinstance(e.meta, dict)
    assert e.meta.get("locked_by") == "p_other"
    assert int(e.meta.get("locked_tick")) == 95
    assert int(e.meta.get("stale_after_tick")) == 95 + 30
