from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command


def _load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def test_sprint_j_onboarding_rewards_and_ui_views(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=100)

    # enable UX features via ux_config (ops-only gate)
    cfg = {
        "schema": "ux_config_v1",
        "enable": {
            "onboarding_objectives": True,
            "quest_rewards": True,
            "ui_views": True,
            "map_pois": True,
        },
    }
    (wd / "ux_config.json").write_text(json.dumps(cfg, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # register player
    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, client_request_id="reg1")
    repo_root = Path(__file__).resolve().parents[1]
    contract = str(repo_root / "game" / "contracts" / "game_contract_v0.json")
    run_tick(str(wd), contract_path=contract)

    # force farm=1 and militia=5 to complete steps quickly
    villages = _load(wd / "villages.json")
    vmap = villages.get("villages") or {}
    vid = next(k for k, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p1")
    vmap[vid].setdefault("buildings", {})
    vmap[vid]["buildings"]["farm"] = 1
    vmap[vid].setdefault("troops", {})
    vmap[vid]["troops"]["militia"] = 5
    (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # set per_player stats for expedition+trade and flag starvation seen
    world = _load(wd / "world.json")
    world.setdefault("stats", {})
    world["stats"].setdefault("per_player", {})
    world["stats"]["per_player"].setdefault("p1", {})
    world["stats"]["per_player"]["p1"]["expeditions_resolved"] = 1
    world["stats"]["per_player"]["p1"]["market_trades"] = 1
    (wd / "world.json").write_text(json.dumps(world, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    players = _load(wd / "players.json")
    players["players"]["p1"].setdefault("ux_flags", {})
    players["players"]["p1"]["ux_flags"]["starvation_seen"] = True
    (wd / "players.json").write_text(json.dumps(players, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # run tick -> should apply ux + claim rewards + write ui views + map pois
    res = run_tick(str(wd), contract_path=contract)
    assert res.get("status") == "ok"

    # ui views written
    assert (wd / "ui" / "ux_views_v1.json").exists()
    assert (wd / "ui" / "map_pois_v1.json").exists()

    # at least one reward claimed should be in audit events
    audit = _load(wd / "audit.json")
    evs = audit.get("events_applied") or []
    assert any(isinstance(e, dict) and e.get("type") == "QUEST_REWARD_CLAIMED" for e in evs)

    # items.json updated
    items = _load(wd / "items.json")
    inv = (((items.get("players") or {}).get("p1") or {}).get("fungible") or {})
    assert isinstance(inv, dict) and len(inv) > 0
