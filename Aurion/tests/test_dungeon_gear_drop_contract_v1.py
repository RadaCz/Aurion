"""D1.3.1: fail-closed dungeon gear drop when content contract is invalid."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from game.gear.hero_gear_drop_contract_v1 import HeroGearDropContractError, resolve_hero_gear_drop

REPO = Path(__file__).resolve().parents[1]


def _legendary_roll_hex() -> str:
    tables = json.loads((REPO / "game" / "content" / "gear_drop_tables_v1.json").read_text(encoding="utf-8"))
    rw = (((tables.get("hero_gear_drops") or {}).get("dungeon_tier_tables") or {})
          .get("3") or {}).get("rarity_weights") or {}
    for i in range(256):
        roll_hex = hashlib.sha256(f"legendary_hunt_{i}".encode("utf-8")).hexdigest()
        roll = int(roll_hex[:8], 16)
        pairs = [(k, int(w)) for k, w in sorted(rw.items()) if int(w or 0) > 0]
        total = sum(w for _, w in pairs)
        pick = roll % total
        acc = 0
        for k, w in pairs:
            acc += w
            if pick < acc and k == "legendary":
                return roll_hex
    pytest.fail("no legendary roll found")


def test_resolve_raises_gear_template_missing_for_rarity() -> None:
    roll_hex = _legendary_roll_hex()
    with pytest.raises(HeroGearDropContractError) as exc:
        resolve_hero_gear_drop(
            repo_root=REPO,
            tier=3,
            roll_hex=roll_hex,
            gear_templates=[],
        )
    assert exc.value.code == "gear_template_missing_for_rarity"
    assert exc.value.rarity == "legendary"


def test_dungeon_clear_not_committed_on_invalid_gear_contract(tmp_path: Path, monkeypatch) -> None:
    from game.client_writer import write_command
    from game.mvp.dungeon_raid import apply_dungeon_raid
    from game.mvp.tick_runner import init_workdir, run_tick

    contract = REPO / "game" / "contracts" / "game_contract_v0.json"
    init_workdir(str(tmp_path), seed=1, season_length_ticks=100)
    (tmp_path / "world_config.json").write_text(json.dumps({
        "schema": "world_config_v1",
        "dungeon": {"run_enabled": True,
                    # 2026-07-20: the live path now enforces the squad cap (P10
                    # transplant). These pins predate the cap and their subject is
                    # keys/gear/determinism, not party size — with a legal party they
                    # could not win room 1 at all (P1). Opt out explicitly via config;
                    # the cap itself is pinned by test_contract_art7_* tests.
                    "squad_cap": 99},
        "pve": {"require_dungeon_key": True},
    }, sort_keys=True) + "\n", encoding="utf-8")

    x, y = 6, 0
    write_command(str(tmp_path), "p1", "REGISTER", {"nickname": "P", "village_name": "V", "x": 0, "y": 0}, "reg")
    write_command(str(tmp_path), "p1", "HERO_CREATE", {}, "hero")
    run_tick(str(tmp_path), contract_path=str(contract))

    vdoc = json.loads((tmp_path / "villages.json").read_text(encoding="utf-8"))
    vid = next(
        k for k, v in (vdoc.get("villages") or {}).items()
        if isinstance(v, dict) and str(v.get("owner_id") or "") == "p1"
    )

    (tmp_path / "items.json").write_text(json.dumps({
        "schema": "items_v1",
        "schema_version": 1,
        "players": {"p1": {"fungible": {"key/dungeon_t1": 1}}},
    }, sort_keys=True) + "\n", encoding="utf-8")
    vdoc["villages"][vid]["troops"] = {"militia": 50}
    (tmp_path / "villages.json").write_text(json.dumps(vdoc, sort_keys=True) + "\n", encoding="utf-8")

    def _boom(**kwargs):
        raise HeroGearDropContractError("gear_template_missing_for_rarity", rarity="legendary", tier=3)

    monkeypatch.setattr("game.gear.hero_gear_drop_contract_v1.resolve_hero_gear_drop", _boom)

    runs = {
        "schema": "dungeon_runs_v1",
        "runs": {
            "r1": {
                "run_id": "r1",
                "player_id": "p1",
                "x": x,
                "y": y,
                "tier": 1,
                "room": 3,
                "status": "ACTIVE",
                "key_consumed": True,
                "modifiers": [],
            }
        },
    }
    (tmp_path / "dungeon_runs.json").write_text(json.dumps(runs, sort_keys=True) + "\n", encoding="utf-8")

    world = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    cmd = {
        "player_id": "p1",
        "payload": {"x": x, "y": y, "troops": {"militia": 50}, "choice": "hold", "from_village_id": vid},
    }
    result = apply_dungeon_raid(world, cmd, str(tmp_path))
    assert result.get("applied") is False
    assert result.get("error") == "gear_template_missing_for_rarity"
    run_after = json.loads((tmp_path / "dungeon_runs.json").read_text(encoding="utf-8"))["runs"]["r1"]
    assert str(run_after.get("status") or "") == "ACTIVE"
    keys_left = json.loads((tmp_path / "items.json").read_text(encoding="utf-8"))["players"]["p1"]["fungible"]["key/dungeon_t1"]
    assert int(keys_left) == 1
    reports = list((tmp_path / "reports").glob("dungeon_*.json"))
    assert reports == []


def test_gear_contract_fix_and_retry_clears_run_once(tmp_path: Path, monkeypatch) -> None:
    from game.client_writer import write_command
    from game.mvp.dungeon_raid import apply_dungeon_raid
    from game.mvp.tick_runner import init_workdir, run_tick

    contract = REPO / "game" / "contracts" / "game_contract_v0.json"
    init_workdir(str(tmp_path), seed=1, season_length_ticks=100)
    (tmp_path / "world_config.json").write_text(json.dumps({
        "schema": "world_config_v1",
        "dungeon": {"run_enabled": True,
                    # 2026-07-20: the live path now enforces the squad cap (P10
                    # transplant). These pins predate the cap and their subject is
                    # keys/gear/determinism, not party size — with a legal party they
                    # could not win room 1 at all (P1). Opt out explicitly via config;
                    # the cap itself is pinned by test_contract_art7_* tests.
                    "squad_cap": 99},
        "pve": {"require_dungeon_key": True},
    }, sort_keys=True) + "\n", encoding="utf-8")

    x, y = 6, 0
    write_command(str(tmp_path), "p1", "REGISTER", {"nickname": "P", "village_name": "V", "x": 0, "y": 0}, "reg")
    write_command(str(tmp_path), "p1", "HERO_CREATE", {}, "hero")
    run_tick(str(tmp_path), contract_path=str(contract))

    vdoc = json.loads((tmp_path / "villages.json").read_text(encoding="utf-8"))
    vid = next(
        k for k, v in (vdoc.get("villages") or {}).items()
        if isinstance(v, dict) and str(v.get("owner_id") or "") == "p1"
    )
    (tmp_path / "items.json").write_text(json.dumps({
        "schema": "items_v1",
        "schema_version": 1,
        "players": {"p1": {"fungible": {"key/dungeon_t1": 1}}},
    }, sort_keys=True) + "\n", encoding="utf-8")
    vdoc["villages"][vid]["troops"] = {"militia": 50}
    (tmp_path / "villages.json").write_text(json.dumps(vdoc, sort_keys=True) + "\n", encoding="utf-8")

    calls = {"n": 0}
    import game.gear.hero_gear_drop_contract_v1 as gear_contract

    real_resolve = gear_contract.resolve_hero_gear_drop

    def _fail_once(**kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise HeroGearDropContractError("gear_template_missing_for_rarity", rarity="legendary", tier=3)
        return real_resolve(**kwargs)

    monkeypatch.setattr(gear_contract, "resolve_hero_gear_drop", _fail_once)

    runs = {
        "schema": "dungeon_runs_v1",
        "runs": {
            "r1": {
                "run_id": "r1",
                "player_id": "p1",
                "x": x,
                "y": y,
                "tier": 1,
                "room": 3,
                "status": "ACTIVE",
                "key_consumed": True,
                "modifiers": [],
            }
        },
    }
    (tmp_path / "dungeon_runs.json").write_text(json.dumps(runs, sort_keys=True) + "\n", encoding="utf-8")
    world = json.loads((tmp_path / "world.json").read_text(encoding="utf-8"))
    cmd = {
        "player_id": "p1",
        "payload": {"x": x, "y": y, "troops": {"militia": 50}, "choice": "hold", "from_village_id": vid},
    }

    fail = apply_dungeon_raid(world, cmd, str(tmp_path))
    assert fail.get("applied") is False
    assert json.loads((tmp_path / "dungeon_runs.json").read_text(encoding="utf-8"))["runs"]["r1"]["status"] == "ACTIVE"

    ok = apply_dungeon_raid(world, cmd, str(tmp_path))
    assert ok.get("applied") is True
    cleared = json.loads((tmp_path / "dungeon_runs.json").read_text(encoding="utf-8"))["runs"]["r1"]
    assert str(cleared.get("status") or "") == "CLEARED"
    assert calls["n"] >= 2
