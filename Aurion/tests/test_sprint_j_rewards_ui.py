from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command


def _load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _setup_world_with_objectives_ready(tmp_path: Path) -> tuple[Path, str]:
    """Register p1, enable Sprint J UX, and force the expedition + trade stats so the
    NEXT run_tick transitions daily_expedition/daily_trade from not-done to done. The
    returned world is one run_tick away from a done-edge on both daily objectives."""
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

    return wd, contract


def _quest_reward_claims(wd: Path) -> list:
    audit = _load(wd / "audit.json")
    evs = audit.get("events_applied") or []
    return [e for e in evs if isinstance(e, dict) and e.get("type") == "QUEST_REWARD_CLAIMED"]


def _fungible(wd: Path) -> dict:
    items = _load(wd / "items.json")
    return (((items.get("players") or {}).get("p1") or {}).get("fungible") or {})


def test_sprint_j_onboarding_rewards_and_ui_views(tmp_path: Path) -> None:
    wd, contract = _setup_world_with_objectives_ready(tmp_path)

    # run tick -> should apply ux + claim rewards + write ui views + map pois
    res = run_tick(str(wd), contract_path=contract)
    assert res.get("status") == "ok"

    # ui views written
    assert (wd / "ui" / "ux_views_v1.json").exists()
    assert (wd / "ui" / "map_pois_v1.json").exists()

    # at least one reward claimed should be in audit events. Regression guard: the
    # prev-objectives snapshot must be copied by value, not aliased to the live dict
    # that apply_ux_tick mutates in place — otherwise the done0->done1 edge never
    # fires and this stays empty.
    assert _quest_reward_claims(wd), "expected a QUEST_REWARD_CLAIMED on the objective done-edge"

    # items.json updated
    assert len(_fungible(wd)) > 0


def test_sprint_j_objective_reward_claimed_exactly_once(tmp_path: Path) -> None:
    """Exactly-once: the objective reward mints on the done-edge tick and is NOT
    re-minted on a replay tick where the objective is already done (no new edge)."""
    wd, contract = _setup_world_with_objectives_ready(tmp_path)

    # edge tick: daily_expedition/daily_trade transition to done -> reward claimed.
    run_tick(str(wd), contract_path=contract)
    claims1 = _quest_reward_claims(wd)
    assert claims1, "edge tick should claim the objective reward"
    # 2026-07-23: the daily_expedition reward is now a tier-2 key (t1 is the onboarding's
    # one-time first-key; the daily grants the recurring higher-tier faucet so the first
    # expedition no longer double-mints t1).
    keys_after_first = int(_fungible(wd).get("key/dungeon_t2", 0) or 0)
    assert keys_after_first >= 1, "daily_expedition reward mints a dungeon key"

    # replay tick: objective already done, no done-edge -> no second claim, no re-mint.
    run_tick(str(wd), contract_path=contract)
    claims2 = _quest_reward_claims(wd)
    assert claims2 == [], f"replay tick must not re-claim, got {claims2!r}"
    keys_after_replay = int(_fungible(wd).get("key/dungeon_t2", 0) or 0)
    assert keys_after_replay == keys_after_first, "reward must not double-mint on replay"
