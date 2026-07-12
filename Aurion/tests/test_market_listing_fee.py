from pathlib import Path
import json

from game.mvp.market import create_offer


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _mk_workdir(tmp_path: Path) -> str:
    wd = tmp_path / "wd"
    wd.mkdir()
    _write(wd / "world.json", {"schema": "world_v0", "tick": 100})
    _write(wd / "world_config.json", {"market": {"listing_fee": {"wood": 10}}})
    _write(wd / "players.json", {"schema": "players_v0", "players": {"p_seller": {"village_id": "v_s"}}})
    _write(wd / "villages.json", {
        "schema": "villages_v0",
        "villages": {
            "v_s": {"owner_id": "p_seller", "buildings": {"market": 1}, "resources": {"wood": 50, "clay": 0, "iron": 0, "food": 0}},
        },
    })
    return str(wd)


def test_market_listing_fee_is_sunk(tmp_path: Path):
    wd = _mk_workdir(tmp_path)
    res = create_offer(wd, player_id="p_seller", give={"wood": 10}, get={"clay": 5})
    assert res["ok"] is True

    villages = json.loads((Path(wd) / "villages.json").read_text(encoding="utf-8"))
    v = villages["villages"]["v_s"]
    assert int(v.get("resources", {}).get("wood") or 0) == 40

    market = json.loads((Path(wd) / "market.json").read_text(encoding="utf-8"))
    off = market["offers"][res["offer_id"]]
    assert off.get("listing_fee") == {"wood": 10}
