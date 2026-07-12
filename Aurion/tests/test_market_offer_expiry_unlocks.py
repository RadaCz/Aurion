from pathlib import Path
import json

from game.mvp.market import create_offer, reconcile_trade_journal


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _mk_workdir(tmp_path: Path) -> str:
    wd = tmp_path / "wd"
    wd.mkdir()
    _write(wd / "world.json", {"schema": "world_v0", "tick": 100})
    _write(wd / "world_config.json", {"market": {"offer_ttl_ticks": 1}})
    _write(wd / "players.json", {"schema": "players_v0", "players": {"p_seller": {"village_id": "v_s"}, "p_buyer": {"village_id": "v_b"}}})
    _write(wd / "villages.json", {
        "schema": "villages_v0",
        "villages": {
            "v_s": {"owner_id": "p_seller", "buildings": {"market": 1}, "resources": {"wood": 500, "clay": 0, "iron": 0, "food": 0}},
            "v_b": {"owner_id": "p_buyer", "buildings": {"market": 1}, "resources": {"wood": 0, "clay": 500, "iron": 0, "food": 0}},
        },
    })
    return str(wd)


def test_offer_expiry_unlocks(tmp_path: Path):
    wd = _mk_workdir(tmp_path)
    created = create_offer(wd, player_id="p_seller", give={"wood": 100}, get={"clay": 60})
    oid = created["offer_id"]

    # force-lock offer
    mp = Path(wd) / "market.json"
    mdoc = json.loads(mp.read_text(encoding="utf-8"))
    off = mdoc["offers"][oid]
    off["status"] = "LOCKED"
    off["locked_by"] = "p_buyer"
    off["locked_tick"] = 100
    mp.write_text(json.dumps(mdoc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # advance tick beyond expiry
    _write(Path(wd) / "world.json", {"schema": "world_v0", "tick": 102})
    reconcile_trade_journal(wd)

    mdoc = json.loads(mp.read_text(encoding="utf-8"))
    off = mdoc["offers"][oid]
    assert off.get("status") == "EXPIRED"
    assert "locked_by" not in off
