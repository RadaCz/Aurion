from pathlib import Path
import json
import pytest

from game.mvp.market import create_offer, accept_offer, MarketError


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _mk_workdir(tmp_path: Path) -> str:
    wd = tmp_path / "wd"
    wd.mkdir()
    _write(wd / "world.json", {"schema": "world_v0", "tick": 100})
    _write(wd / "players.json", {"schema": "players_v0", "players": {
        "p_seller": {"village_id": "v_s"},
        "p_buyer": {"village_id": "v_b"},
        "p_snake": {"village_id": "v_c"},
    }})
    _write(wd / "villages.json", {
        "schema": "villages_v0",
        "villages": {
            "v_s": {"owner_id": "p_seller", "buildings": {"market": 1}, "resources": {"wood": 300, "clay": 0, "iron": 0, "food": 0}},
            "v_b": {"owner_id": "p_buyer", "buildings": {"market": 1}, "resources": {"wood": 0, "clay": 300, "iron": 0, "food": 0}},
            "v_c": {"owner_id": "p_snake", "buildings": {"market": 1}, "resources": {"wood": 0, "clay": 300, "iron": 0, "food": 0}},
        }
    })
    return str(wd)


def test_market_offer_taken_once(tmp_path: Path):
    wd = _mk_workdir(tmp_path)
    created = create_offer(wd, player_id="p_seller", give={"wood": 100}, get={"clay": 60})
    oid = created["offer_id"]

    res = accept_offer(wd, player_id="p_buyer", offer_id=oid)
    assert res["ok"] is True

    with pytest.raises(MarketError):
        accept_offer(wd, player_id="p_snake", offer_id=oid)
