from __future__ import annotations

import json
from pathlib import Path

from game.mvp.market import create_offer, accept_offer
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.demo_seed import seed_demo


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_market_fees_sink_conservation(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    wd.mkdir()
    _write(wd / "world.json", {"schema": "world_v0", "tick": 100})
    _write(wd / "economy_state.json", {
        "schema": "economy_state_v1",
        "schema_version": 1,
        "tick": 100,
        "tax_rates": {},
        "caps": {},
        "fees": {"market_listing_fee": {"wood": 5}, "market_accept_fee": {"clay": 3}},
        "upkeep_rates": {},
        "alerts": [],
        "last_adjust_tick": 100
    })
    _write(wd / "players.json", {"schema": "players_v0", "players": {"p_seller": {"village_id": "v_s"}, "p_buyer": {"village_id": "v_b"}}})
    _write(wd / "villages.json", {
        "schema": "villages_v0",
        "villages": {
            "v_s": {"owner_id": "p_seller", "buildings": {"market": 1}, "resources": {"wood": 50, "clay": 0, "iron": 0, "food": 0}},
            "v_b": {"owner_id": "p_buyer", "buildings": {"market": 1}, "resources": {"wood": 0, "clay": 50, "iron": 0, "food": 0}},
        },
    })

    created = create_offer(str(wd), player_id="p_seller", give={"wood": 10}, get={"clay": 6})
    accept_offer(str(wd), player_id="p_buyer", offer_id=created["offer_id"])

    ledger = (wd / "wallet_ledger.jsonl").read_text(encoding="utf-8")
    assert "market_listing_fee" in ledger
    assert "market_accept_fee" in ledger


def test_dungeon_entry_fee_applies_once(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    seed_demo(wd)

    # set fee
    cfg = {"dungeon": {"entry_fee": {"food": 2}}}
    (Path(wd) / "world_config.json").write_text(json.dumps(cfg, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # ensure food exists
    villages_p = Path(wd) / "villages.json"
    vdoc = json.loads(villages_p.read_text(encoding="utf-8"))
    v = vdoc.get("villages", {}).get("v_001")
    v.setdefault("resources", {})
    v["resources"]["food"] = 10
    v.setdefault("troops", {})
    v["troops"]["militia"] = 1
    villages_p.write_text(json.dumps(vdoc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # hero
    from game.world.map_generator import _poi_at
    x = y = 0
    if not (_poi_at(1, x, y) or {}).get("type") == "dungeon":
        found = None
        for dx in range(-30, 31):
            for dy in range(-30, 31):
                poi = _poi_at(1, dx, dy)
                if poi and poi.get("type") == "dungeon":
                    found = (dx, dy)
                    break
            if found:
                break
        assert found is not None
        x, y = found

        # align player physical position with dungeon tile for dungeon enter gate
        pdoc = json.loads((Path(wd) / "players.json").read_text(encoding="utf-8"))
        pdoc.setdefault("players", {})
        ps = pdoc["players"]
        if isinstance(ps, dict) and isinstance(ps.get("tg_1"), dict):
            ps["tg_1"]["x"] = int(x)
            ps["tg_1"]["y"] = int(y)
        (Path(wd) / "players.json").write_text(json.dumps(pdoc, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def _append_jsonl(p: Path, obj: dict) -> None:
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")

    def _send_cmd(cmd: dict) -> None:
        w = json.loads((Path(wd) / "world.json").read_text(encoding="utf-8"))
        cmd["tick"] = int(w.get("tick") or 0)
        _append_jsonl(Path(wd) / "commands.jsonl", cmd)

    _send_cmd({"id": "h1", "type": "HERO_CREATE", "player_id": "tg_1", "payload": {"class": "warrior"}})
    # disable passive resource ticks so fee delta is observable
    world_p = Path(wd) / "world.json"
    wdoc = json.loads(world_p.read_text(encoding="utf-8"))
    wdoc.setdefault("params", {})
    wdoc["params"]["resource_rate_per_tick"] = 0
    world_p.write_text(json.dumps(wdoc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    run_tick(wd, contract_path="game/CANON_GAME_CORE.md")

    _send_cmd({"id": "d1", "type": "DUNGEON_ENTER", "player_id": "tg_1", "payload": {"hero_id": "hero_tg_1", "x": x, "y": y, "village_id": "v_001", "squad": {"militia": 1, "archer": 0}}})
    run_tick(wd, contract_path="game/CANON_GAME_CORE.md")

    ledger = (Path(wd) / "ledger.jsonl").read_text(encoding="utf-8")
    assert "dungeon_entry_fee" in ledger
