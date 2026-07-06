"""Phase 4: New player 60s demo E2E flow.

Simulates a new player onboarding and first 60 seconds of gameplay.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

# Ensure repo root on path
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.status_cli import read_status_summary


def main() -> int:
    """Run 60s demo E2E flow."""
    import argparse
    import tempfile
    import shutil

    ap = argparse.ArgumentParser(description="New player 60s demo E2E")
    ap.add_argument("--workdir", default=None, help="Workdir (default: temp)")
    ap.add_argument("--keep", action="store_true", help="Keep workdir after run")
    args = ap.parse_args()

    if args.workdir:
        workdir = Path(args.workdir)
        workdir.mkdir(parents=True, exist_ok=True)
        cleanup = False
    else:
        workdir = Path(tempfile.mkdtemp(prefix="demo_e2e_"))
        cleanup = True

    try:
        # 1) Initialize world
        contract_path = ROOT / "game" / "contracts" / "game_contract_v0.json"
        init_workdir(str(workdir), seed=42, season_length_ticks=1000)

        # Read initial state
        world_path = workdir / "world.json"
        world = json.loads(world_path.read_text(encoding="utf-8"))
        tick = int(world.get("tick") or 0)

        player_id = "demo_player_001"
        print(f"[1/6] World initialized at tick {tick}")

        # 2) REGISTER player
        from game.client_writer import write_command

        reg_result = write_command(
            str(workdir),
            player_id,
            "REGISTER",
            {"nickname": "DemoPlayer", "village_name": "DemoVillage", "x": 5, "y": 5},
            client_request_id=f"demo_reg_{tick}",
            tick=tick,
        )
        if reg_result.get("status") != "ok":
            print(f"[FAIL] REGISTER failed: {reg_result}")
            return 1
        print(f"[2/6] REGISTER queued: {reg_result.get('command_id')}")

        # 3) Apply tick to materialize REGISTER
        run_tick(str(workdir), contract_path=str(contract_path))
        tick += 1

        # 3A) Verify REGISTER: player must exist
        players = json.loads((workdir / "players.json").read_text(encoding="utf-8"))
        players_map = players.get("players") or {}
        if player_id not in players_map:
            print(f"[FAIL] Player {player_id} not found in players.json after REGISTER")
            return 1

        # 3B) Verify REGISTER: village must exist
        villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
        village_id = None
        for vid, v in (villages.get("villages") or {}).items():
            if isinstance(v, dict) and str(v.get("owner_id") or "") == player_id:
                village_id = str(vid)
                break
        if not village_id:
            print("[FAIL] No village found in villages.json after REGISTER")
            return 1
        print(f"[3/6] REGISTER verified: player={player_id}, village={village_id}")

        # 4) BUILD farm
        build_result = write_command(
            str(workdir),
            player_id,
            "BUILD",
            {"village_id": village_id, "building": "farm"},
            client_request_id=f"demo_build_{tick}",
            tick=tick,
        )
        if build_result.get("status") != "ok":
            print(f"[FAIL] BUILD failed: {build_result}")
            return 1
        print(f"[4/7] BUILD queued: {build_result.get('command_id')}")

        # 5) Run ticks to accumulate resources and apply BUILD
        ticks_to_run = 20
        for i in range(ticks_to_run):
            run_tick(str(workdir), contract_path=str(contract_path))
            tick += 1
            if (i + 1) % 5 == 0:
                print(f"  Tick {tick}...")

        # 5A) Verify BUILD: farm must exist in village buildings
        villages_after = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
        village_after = (villages_after.get("villages") or {}).get(village_id)
        if not isinstance(village_after, dict):
            print(f"[FAIL] Village {village_id} not found after BUILD ticks")
            return 1
        buildings = village_after.get("buildings") or {}
        farm_level = int(buildings.get("farm", 0) or 0)
        if farm_level < 1:
            print(f"[FAIL] Farm not built (level={farm_level}) after BUILD command")
            return 1
        print(f"[5/7] BUILD verified: farm level={farm_level}")

        # 6) TRAIN units
        train_result = write_command(
            str(workdir),
            player_id,
            "TRAIN",
            {"village_id": village_id, "unit": "militia", "count": 5},
            client_request_id=f"demo_train_{tick}",
            tick=tick,
        )
        if train_result.get("status") != "ok":
            print(f"[FAIL] TRAIN failed: {train_result}")
            return 1
        print(f"[6/7] TRAIN queued: {train_result.get('command_id')}")

        # 7) Run more ticks to apply TRAIN
        for i in range(10):
            run_tick(str(workdir), contract_path=str(contract_path))
            tick += 1

        # 7A) Verify TRAIN: units must exist in village troops
        villages_after_train = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
        village_after_train = (villages_after_train.get("villages") or {}).get(village_id)
        if not isinstance(village_after_train, dict):
            print(f"[FAIL] Village {village_id} not found after TRAIN ticks")
            return 1
        troops = village_after_train.get("troops") or {}
        militia_count = int(troops.get("militia", 0) or 0)
        if militia_count < 1:
            print(f"[FAIL] No militia trained (count={militia_count}) after TRAIN command")
            return 1
        print(f"[7/7] TRAIN verified: militia count={militia_count}")

        # 8) ATTACK NPC (find NPC village)
        villages_for_attack = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
        npc_village_id = None
        for vid, v in (villages_for_attack.get("villages") or {}).items():
            if isinstance(v, dict) and str(v.get("owner_id") or "").startswith("npc_"):
                npc_village_id = str(vid)
                break

        if not npc_village_id:
            print("[FAIL] No NPC village found for ATTACK")
            return 1

        attack_result = write_command(
            str(workdir),
            player_id,
            "ATTACK",
            {"from_village_id": village_id, "to_village_id": npc_village_id, "troops": {"militia": 3}},
            client_request_id=f"demo_attack_{tick}",
            tick=tick,
        )
        if attack_result.get("status") != "ok":
            print(f"[FAIL] ATTACK failed: {attack_result}")
            return 1
        print(f"[8/9] ATTACK queued: {attack_result.get('command_id')}")

        # Run ticks to apply ATTACK and generate report (travel time + battle resolution)
        # ATTACK has travel_time_ticks, so we need to run enough ticks for troops to arrive
        # Reports are written during tick processing, so we need enough ticks for full cycle
        max_ticks_for_battle = 20  # Conservative: ensure travel + battle + report write
        battle_reports = []
        for i in range(max_ticks_for_battle):
            run_tick(str(workdir), contract_path=str(contract_path))
            tick += 1

            # Check for battle reports after each tick
            reports_dir = workdir / "reports"
            if reports_dir.exists():
                battle_reports = sorted(reports_dir.glob("battle_*.json"), key=lambda p: p.as_posix())
                if battle_reports:
                    break

        # 8A) Verify ATTACK: battle report must exist
        if not battle_reports:
            reports_dir = workdir / "reports"
            if not reports_dir.exists():
                print("[FAIL] Reports directory not found after ATTACK")
            else:
                print("[FAIL] No battle report found after ATTACK (required, checked up to tick {})".format(tick))
            return 1
        print(f"[9/9] ATTACK verified: battle report={battle_reports[0].name}")

        # 9) Replay verification (MUST exist)
        rep_obj = json.loads((workdir / "reports" / battle_reports[0].name).read_text(encoding="utf-8"))
        replay_ref = rep_obj.get("replay_ref") if isinstance(rep_obj, dict) else None
        replay_path = (replay_ref or {}).get("path") if isinstance(replay_ref, dict) else None
        if not replay_path:
            print("[FAIL] Report missing replay_ref.path")
            return 1
        rp = workdir / str(replay_path)
        if not rp.exists():
            print(f"[FAIL] Replay file not found: {replay_path}")
            return 1
        print(f"[OK] Replay verified: {replay_path}")

        # 10) Final verification
        status = read_status_summary(str(workdir), player_id=player_id)
        if not status:
            print("[FAIL] Could not read player status")
            return 1

        print(f"[OK] Demo E2E complete: tick={tick}, village_id={village_id}, workdir={workdir}")
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print(f"[FAIL] Demo E2E error: {e}")
        return 1
    finally:
        if cleanup and not args.keep:
            shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
