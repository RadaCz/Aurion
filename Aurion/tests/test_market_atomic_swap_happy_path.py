from pathlib import Path
import json

from game.mvp.market import create_offer, accept_offer


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _mk_workdir(tmp_path: Path) -> str:
    wd = tmp_path / "wd"
    wd.mkdir()
    _write(wd / "world.json", {"schema": "world_v0", "tick": 100, "params": {"resource_cap": 1000}})
    _write(wd / "players.json", {"schema": "players_v0", "players": {"p_seller": {"village_id": "v_s"}, "p_buyer": {"village_id": "v_b"}}})
    _write(wd / "villages.json", {
        "schema": "villages_v0",
        "villages": {
            "v_s": {"owner_id": "p_seller", "buildings": {"market": 1}, "resources": {"wood": 500, "clay": 0, "iron": 0, "food": 0}},
            "v_b": {"owner_id": "p_buyer", "buildings": {"market": 1}, "resources": {"wood": 0, "clay": 500, "iron": 0, "food": 0}},
        },
    })
    return str(wd)


def test_market_atomic_swap_happy_path(tmp_path: Path):
    wd = _mk_workdir(tmp_path)
    created = create_offer(wd, player_id="p_seller", give={"wood": 100}, get={"clay": 60})
    oid = created["offer_id"]

    res = accept_offer(wd, player_id="p_buyer", offer_id=oid)
    assert res["ok"] is True

    # buyer receives wood and pays clay
    assert res["buyer"]["after"]["wood"] == res["buyer"]["before"]["wood"] + 100
    assert res["buyer"]["after"]["clay"] == res["buyer"]["before"]["clay"] - 60

    # seller loses wood and receives clay
    assert res["seller"]["after"]["wood"] == res["seller"]["before"]["wood"] - 100
    assert res["seller"]["after"]["clay"] == res["seller"]["before"]["clay"] + 60

    # journal contains REQUEST + COMMIT
    jpath = Path(wd) / "trade_events.jsonl"
    assert jpath.exists()
    lines = [x for x in jpath.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert any('"TRADE_ACCEPT_REQUEST"' in ln for ln in lines)
    assert any('"TRADE_ACCEPT_COMMIT"' in ln for ln in lines)
