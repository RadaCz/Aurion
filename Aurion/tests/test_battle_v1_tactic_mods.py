"""Test that battle tactics actually modify battle outcomes.

Same armies, different tactics → different results.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil

from game.client_writer import write_command, ensure_player_and_village
from game.mvp.tick_runner import init_workdir, run


def _load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def test_aggressive_push_vs_fortify_delay_damage_difference(tmp_path: Path) -> None:
    """AGGRESSIVE_PUSH should produce higher attacker damage in clash phase than FORTIFY_DELAY."""
    base = tmp_path / "wd_base"
    base.mkdir()

    init_workdir(str(base), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    ensure_player_and_village(str(base), "p1", player_name="Alice", village_name="A", client_request_id="t_tac_a")
    ensure_player_and_village(str(base), "p2", player_name="Bob", village_name="B", client_request_id="t_tac_b")
    run(str(base), contract_path=contract, ticks=1)

    villages = _load_json(base / "villages.json")
    vmap = villages.get("villages") or {}
    v1 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p1")
    v2 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p2")

    # 2026-07-13 Round 3 friction rebase: top up resources for TRAIN.
    for _vid in (v1, v2):
        _v = vmap.get(_vid) or {}
        _res = _v.get("resources") or {}
        _res["wood"] = max(int(_res.get("wood") or 0), 200)
        _res["clay"] = max(int(_res.get("clay") or 0), 200)
        _res["iron"] = max(int(_res.get("iron") or 0), 100)
        _res["food"] = max(int(_res.get("food") or 0), 100)
        _v["resources"] = _res
        vmap[_vid] = _v
    villages["villages"] = vmap
    (base / "villages.json").write_text(
        json.dumps(villages, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    # Train equal troops
    write_command(str(base), "p1", "TRAIN", {"village_id": v1, "unit": "militia", "count": 10}, client_request_id="t_train1")
    write_command(str(base), "p2", "TRAIN", {"village_id": v2, "unit": "militia", "count": 10}, client_request_id="t_train2")
    # 76ec227: 10 militia trains in ceil(10/5)*2 = 4 ticks — run long enough for the army to be ready.
    run(str(base), contract_path=contract, ticks=5)

    # Compare tactics using two independent workdirs (avoid rollback/cursor hacks)
    wd_agg = tmp_path / "wd_agg"
    wd_fort = tmp_path / "wd_fort"
    shutil.copytree(base, wd_agg)
    shutil.copytree(base, wd_fort)

    def _clash_attacker_damage(wd: Path, attacker_tactic: str, defender_tactic: str) -> int:
        write_command(
            str(wd),
            "p1",
            "ATTACK",
            {
                "from_village_id": v1,
                "to_village_id": v2,
                "troops": {"militia": 8},
                "attacker_tactic": attacker_tactic,
                "defender_tactic": defender_tactic,
            },
            client_request_id=f"t_attack_{attacker_tactic}",
        )
        run(str(wd), contract_path=contract, ticks=6)
        rep = _load_json(sorted((wd / "reports").glob("battle_*.json"))[-1])
        replay_ref = rep.get("replay_ref") or {}
        replay = _load_json(wd / replay_ref.get("path", "").replace("replays/", "replays/"))
        clash = next((p for p in replay.get("phases", []) if p.get("id") == "clash"), None)
        assert clash is not None, "clash phase should exist in replay"
        events = [ev for ev in clash.get("events", []) if ev.get("type") == "damage" and ev.get("side") == "attacker"]
        assert events, "should have attacker damage events in clash"
        return sum(int(ev.get("amount", 0)) for ev in events)

    atk_damage_agg = _clash_attacker_damage(wd_agg, "AGGRESSIVE_PUSH", "FORTIFY_DELAY")
    atk_damage_fort = _clash_attacker_damage(wd_fort, "FORTIFY_DELAY", "FORTIFY_DELAY")
    
    # AGGRESSIVE_PUSH should deal more damage in clash than FORTIFY_DELAY
    # (AGGRESSIVE_PUSH has 1.10 damage_mult in clash, FORTIFY_DELAY has 0.95)
    assert atk_damage_agg > atk_damage_fort, (
        f"AGGRESSIVE_PUSH should deal more damage in clash than FORTIFY_DELAY: "
        f"{atk_damage_agg} <= {atk_damage_fort}"
    )


def test_tactic_modifiers_applied_in_replay(tmp_path: Path) -> None:
    """Verify tactic phase modifiers are recorded in replay."""
    wd = tmp_path / "wd_tac_mods"
    wd.mkdir()
    
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")
    
    ensure_player_and_village(str(wd), "p1", player_name="Alice", village_name="A", client_request_id="t_mod_a")
    ensure_player_and_village(str(wd), "p2", player_name="Bob", village_name="B", client_request_id="t_mod_b")
    run(str(wd), contract_path=contract, ticks=1)
    
    villages = _load_json(wd / "villages.json")
    vmap = villages.get("villages") or {}
    v1 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p1")
    v2 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p2")
    
    write_command(str(wd), "p1", "TRAIN", {"village_id": v1, "unit": "militia", "count": 5}, client_request_id="t_train1")
    write_command(str(wd), "p2", "TRAIN", {"village_id": v2, "unit": "militia", "count": 3}, client_request_id="t_train2")
    run(str(wd), contract_path=contract, ticks=3)
    
    write_command(
        str(wd),
        "p1",
        "ATTACK",
        {
            "from_village_id": v1,
            "to_village_id": v2,
            "troops": {"militia": 4},
            "attacker_tactic": "AGGRESSIVE_PUSH",
            "defender_tactic": "FORTIFY_DELAY",
        },
        client_request_id="t_attack_mods",
    )
    run(str(wd), contract_path=contract, ticks=6)
    
    rep = _load_json(sorted((wd / "reports").glob("battle_*.json"))[-1])
    replay_ref = rep.get("replay_ref") or {}
    replay = _load_json(wd / replay_ref.get("path", "").replace("replays/", "replays/"))
    
    # Verify tactics are recorded
    assert replay.get("attacker", {}).get("tactic") == "AGGRESSIVE_PUSH"
    assert replay.get("defender", {}).get("tactic") == "FORTIFY_DELAY"
    
    # Verify phase_mods_applied events exist in each phase
    for phase in replay.get("phases", []):
        phase_id = phase.get("id")
        events = phase.get("events", [])
        mods_event = next((ev for ev in events if ev.get("type") == "phase_mods_applied"), None)
        assert mods_event is not None, f"phase {phase_id} should have phase_mods_applied event"
        
        # Verify modifiers are present
        atk_mods = mods_event.get("attacker", {})
        def_mods = mods_event.get("defender", {})
        assert "damage_mult" in atk_mods, f"attacker should have damage_mult in {phase_id}"
        assert "defense_mult" in atk_mods, f"attacker should have defense_mult in {phase_id}"
        assert "morale_mult" in atk_mods, f"attacker should have morale_mult in {phase_id}"
        assert "damage_mult" in def_mods, f"defender should have damage_mult in {phase_id}"
        assert "defense_mult" in def_mods, f"defender should have defense_mult in {phase_id}"
        assert "morale_mult" in def_mods, f"defender should have morale_mult in {phase_id}"

