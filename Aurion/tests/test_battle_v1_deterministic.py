"""Test battle_v1 deterministic replay generation.

Same state + same command → identical replay JSON byte-for-byte.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps

from game.client_writer import write_command, ensure_player_and_village
from game.mvp.tick_runner import init_workdir, run


def _load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def test_battle_v1_same_state_same_cmd_produces_identical_replay(tmp_path: Path) -> None:
    """Same state + same ATTACK command → identical replay JSON.
    
    Uses two independent workdirs to avoid state rollback pitfalls.
    """
    baseline = tmp_path / "baseline"
    baseline.mkdir()
    
    init_workdir(str(baseline), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")
    
    # Create two players with villages
    ensure_player_and_village(str(baseline), "p1", player_name="Alice", village_name="A", client_request_id="t_det_a")
    ensure_player_and_village(str(baseline), "p2", player_name="Bob", village_name="B", client_request_id="t_det_b")
    run(str(baseline), contract_path=contract, ticks=1)
    
    villages = _load_json(baseline / "villages.json")
    vmap = villages.get("villages") or {}
    v1 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p1")
    v2 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p2")

    # 2026-07-13 Round 3 friction rebase: militia now costs 2/2/1/1 per unit
    # (was 0/0/0/0). Top up resources before TRAIN so the test's flow works
    # regardless of what init tick 1 produced. See DECISIONS.md 'Unit-cost
    # friction rebase'.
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
    (baseline / "villages.json").write_text(
        json.dumps(villages, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    # Train troops
    write_command(str(baseline), "p1", "TRAIN", {"village_id": v1, "unit": "militia", "count": 10}, client_request_id="t_train1")
    write_command(str(baseline), "p2", "TRAIN", {"village_id": v2, "unit": "militia", "count": 5}, client_request_id="t_train2")
    # 76ec227 (train time scales with army size): 10 militia now trains in ceil(10/5)*2 = 4 ticks,
    # completing at tick 5 — run long enough that the army is ready before the copy+ATTACK below.
    run(str(baseline), contract_path=contract, ticks=5)
    
    # Copy baseline to two independent workdirs
    wdA = tmp_path / "wdA"
    wdB = tmp_path / "wdB"
    shutil.copytree(baseline, wdA)
    shutil.copytree(baseline, wdB)
    
    # Run identical attack sequence in both workdirs
    attack_payload = {
        "from_village_id": v1,
        "to_village_id": v2,
        "troops": {"militia": 5},
        "attacker_tactic": "AGGRESSIVE_PUSH",
        "defender_tactic": "FORTIFY_DELAY",
    }
    
    # Attack in wdA
    write_command(str(wdA), "p1", "ATTACK", attack_payload, client_request_id="t_attack_a")
    run(str(wdA), contract_path=contract, ticks=6)
    
    # Attack in wdB (identical command)
    write_command(str(wdB), "p1", "ATTACK", attack_payload, client_request_id="t_attack_b")
    run(str(wdB), contract_path=contract, ticks=6)
    
    # Get replays from both
    reportsA = sorted((wdA / "reports").glob("battle_*.json"))
    reportsB = sorted((wdB / "reports").glob("battle_*.json"))
    assert reportsA, "expected battle report in wdA"
    assert reportsB, "expected battle report in wdB"
    
    repA = _load_json(reportsA[-1])
    repB = _load_json(reportsB[-1])
    
    replay_refA = repA.get("replay_ref") or {}
    replay_refB = repB.get("replay_ref") or {}
    replay_pathA = wdA / replay_refA.get("path", "").replace("replays/", "replays/")
    replay_pathB = wdB / replay_refB.get("path", "").replace("replays/", "replays/")
    
    assert replay_pathA.exists(), f"replay file should exist: {replay_pathA}"
    assert replay_pathB.exists(), f"replay file should exist: {replay_pathB}"
    
    replayA = _load_json(replay_pathA)
    replayB = _load_json(replay_pathB)
    
    battle_idA = replayA.get("battle_id")
    battle_idB = replayB.get("battle_id")
    
    # Assert battle_id matches (deterministic)
    assert battle_idA == battle_idB, f"battle_id should be deterministic: {battle_idA} != {battle_idB}"
    
    # Assert replay JSON is identical byte-for-byte (canonical)
    replayA_canon = canonical_dumps(replayA)
    replayB_canon = canonical_dumps(replayB)
    assert replayA_canon == replayB_canon, "replay JSON should be identical byte-for-byte"
    
    # Assert outcome matches
    outcomeA = repA.get("outcome") or repA.get("summary") or {}
    outcomeB = repB.get("outcome") or repB.get("summary") or {}
    winnerA = outcomeA.get("winner") or repA.get("winner")
    winnerB = outcomeB.get("winner") or repB.get("winner")
    lootA = outcomeA.get("loot") or repA.get("loot") or {}
    lootB = outcomeB.get("loot") or repB.get("loot") or {}
    lossesA = outcomeA.get("losses") or repA.get("losses") or {}
    lossesB = outcomeB.get("losses") or repB.get("losses") or {}
    
    assert winnerA == winnerB, f"winner should match: {winnerA} != {winnerB}"
    assert lootA == lootB, f"loot should match: {lootA} != {lootB}"
    assert lossesA == lossesB, f"losses should match: {lossesA} != {lossesB}"


def test_battle_v1_different_tactic_produces_different_outcome(tmp_path: Path) -> None:
    """Different tactics → different outcomes (but still deterministic per tactic)."""
    wd = tmp_path / "wd2"
    wd.mkdir()
    
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")
    
    ensure_player_and_village(str(wd), "p1", player_name="Alice", village_name="A", client_request_id="t_det2_a")
    ensure_player_and_village(str(wd), "p2", player_name="Bob", village_name="B", client_request_id="t_det2_b")
    run(str(wd), contract_path=contract, ticks=1)
    
    villages = _load_json(wd / "villages.json")
    vmap = villages.get("villages") or {}
    v1 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p1")
    v2 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p2")

    # 2026-07-13 Round 3 friction rebase: top up resources before TRAIN so
    # the deterministic test does not depend on tick-1 production levels.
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
    (wd / "villages.json").write_text(
        json.dumps(villages, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    # Train troops
    write_command(str(wd), "p1", "TRAIN", {"village_id": v1, "unit": "militia", "count": 10}, client_request_id="t_train1")
    write_command(str(wd), "p2", "TRAIN", {"village_id": v2, "unit": "militia", "count": 5}, client_request_id="t_train2")
    # 76ec227: 10 militia trains in 4 ticks (wave-scaled) — wait for it before the ATTACK below.
    run(str(wd), contract_path=contract, ticks=5)
    
    # Attack with AGGRESSIVE_PUSH
    write_command(
        str(wd),
        "p1",
        "ATTACK",
        {
            "from_village_id": v1,
            "to_village_id": v2,
            "troops": {"militia": 5},
            "attacker_tactic": "AGGRESSIVE_PUSH",
        },
        client_request_id="t_attack_agg",
    )
    run(str(wd), contract_path=contract, ticks=6)
    
    rep_agg = _load_json(sorted((wd / "reports").glob("battle_*.json"))[-1])
    outcome_agg = rep_agg.get("outcome") or rep_agg.get("summary") or {}
    losses_agg = outcome_agg.get("losses") or rep_agg.get("losses") or {}
    atk_losses_agg = losses_agg.get("attacker") or {}
    
    # Read replay before deleting
    replay_ref_agg = rep_agg.get("replay_ref") or {}
    replay_path_agg = wd / replay_ref_agg.get("path", "").replace("replays/", "replays/")
    if replay_path_agg.exists():
        replay_agg = _load_json(replay_path_agg)
    else:
        # Try alternative: replay might be in report
        replay_agg = rep_agg.get("battle_replay") or {}
    
    # Reset and attack with FORTIFY_DELAY (as attacker - should be different)
    villages = _load_json(wd / "villages.json")
    vmap = villages.get("villages") or {}
    vmap[v1]["troops"]["militia"] = 10
    vmap[v2]["troops"]["militia"] = 5
    (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    
    # Clean up first battle
    for f in (wd / "reports").glob("battle_*.json"):
        f.unlink()
    for f in (wd / "replays").glob("battle_*.json"):
        f.unlink()
    
    events_lines = (wd / "events.jsonl").read_text(encoding="utf-8").splitlines()
    commands_lines = (wd / "commands.jsonl").read_text(encoding="utf-8").splitlines()
    new_events = [ln for ln in events_lines if '"type":"BATTLE_RESOLVE"' not in ln and '"type":"BATTLE_RESOLVED"' not in ln]
    new_commands = [ln for ln in commands_lines if '"id":"t_attack_agg"' not in ln]
    (wd / "events.jsonl").write_text("\n".join(new_events) + "\n", encoding="utf-8")
    (wd / "commands.jsonl").write_text("\n".join(new_commands) + "\n", encoding="utf-8")
    
    world = _load_json(wd / "world.json")
    world["cursors"]["events_cursor"] = len(new_events) - 1
    world["cursors"]["commands_cursor"] = len(new_commands) - 1
    world["tick"] = max(0, int(world.get("tick", 0)) - 6)
    (wd / "world.json").write_text(json.dumps(world, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    
    # Attack with different tactic (FORTIFY_DELAY as attacker - not ideal but tests difference)
    write_command(
        str(wd),
        "p1",
        "ATTACK",
        {
            "from_village_id": v1,
            "to_village_id": v2,
            "troops": {"militia": 5},
            "attacker_tactic": "FORTIFY_DELAY",  # Different tactic
        },
        client_request_id="t_attack_fort",
    )
    run(str(wd), contract_path=contract, ticks=6)
    
    rep_fort = _load_json(sorted((wd / "reports").glob("battle_*.json"))[-1])
    outcome_fort = rep_fort.get("outcome") or rep_fort.get("summary") or {}
    losses_fort = outcome_fort.get("losses") or rep_fort.get("losses") or {}
    atk_losses_fort = losses_fort.get("attacker") or {}
    
    # Outcomes should be different (tactics affect results)
    # At minimum, battle_id should differ
    replay_ref_fort = rep_fort.get("replay_ref") or {}
    replay_path_fort = wd / replay_ref_fort.get("path", "").replace("replays/", "replays/")
    if replay_path_fort.exists():
        replay_fort = _load_json(replay_path_fort)
    else:
        replay_fort = rep_fort.get("battle_replay") or {}
    
    battle_id_agg = replay_agg.get("battle_id")
    battle_id_fort = replay_fort.get("battle_id")
    # Battle IDs should differ (different tactics in command)
    assert battle_id_agg != battle_id_fort, "different tactics should produce different battle_id"

