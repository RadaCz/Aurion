from pathlib import Path
import json

from game.mvp.market import create_offer, accept_offer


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
    }})
    _write(wd / "villages.json", {
        "schema": "villages_v0",
        "villages": {
            "v_s": {"owner_id": "p_seller", "buildings": {"market": 1}, "resources": {"wood": 300, "clay": 0, "iron": 0, "food": 0}},
            "v_b": {"owner_id": "p_buyer", "buildings": {"market": 1}, "resources": {"wood": 0, "clay": 300, "iron": 0, "food": 0}},
        }
    })
    return str(wd)


def test_market_accept_idempotent_client_tx_id(tmp_path: Path):
    wd = _mk_workdir(tmp_path)
    created = create_offer(wd, player_id="p_seller", give={"wood": 100}, get={"clay": 60})
    oid = created["offer_id"]

    r1 = accept_offer(wd, player_id="p_buyer", offer_id=oid, client_tx_id="tx_1")
    assert r1["ok"] is True
    # retry with same tx should return same trade_id and not apply again
    r2 = accept_offer(wd, player_id="p_buyer", offer_id=oid, client_tx_id="tx_1")
    assert r2["ok"] is True
    assert r2["trade_id"] == r1["trade_id"]
    assert r2["buyer"]["after"] == r1["buyer"]["after"]
