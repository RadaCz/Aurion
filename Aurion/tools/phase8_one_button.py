"""Phase 8: One-button verify/build/freeze.

Unified command that runs all verification, builds gold baseline, and optionally freezes.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

# Ensure repo root on path
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    """One-button verify/build/freeze."""
    ap = argparse.ArgumentParser(description="One-button verify/build/freeze")
    ap.add_argument("--freeze", action="store_true", help="Freeze after verify (set frozen=true)")
    ap.add_argument("--gold", action="store_true", help="Create gold snapshot after verify")
    ap.add_argument("--snapshot-id", default=None, help="Gold snapshot ID (required if not in git repo)")
    ap.add_argument("--skip-tests", action="store_true", help="Skip pytest (faster)")
    ap.add_argument("--season", action="store_true", help="Run season rollover gate (Phase6)")
    ap.add_argument("--season-workdir", default=None, help="Workdir for season rollover")
    ap.add_argument("--season-dry-run", action="store_true", help="Season dry-run")
    args = ap.parse_args()

    steps = []

    # 1) Verify
    print("[1/3] Running VERIFY...")
    verify_cmd = [sys.executable, "verify.py", "pr"]
    if args.skip_tests:
        verify_cmd = [sys.executable, "verify.py", "static"]
    result = subprocess.run(verify_cmd, cwd=ROOT)
    if result.returncode != 0:
        print("[FAIL] VERIFY failed")
        return result.returncode

    # 1.1) KROK 4 lock gate: alliances + market E2E test (only if not skipping tests)
    if not args.skip_tests:
        print("[1.1/3] Running KROK 4 lock gate (alliances + market)...")
        kro4_cmd = [sys.executable, "-m", "pytest", "-q", "tests/test_game_demo_market_alliance_e2e.py"]
        result_kro4 = subprocess.run(kro4_cmd, cwd=ROOT)
        if result_kro4.returncode != 0:
            print("[FAIL] KROK 4 lock gate failed (alliances + market E2E)")
            return result_kro4.returncode

        # 1.2) Public Alpha HTTP flow test
        print("[1.2/3] Running Public Alpha HTTP flow test...")
        alpha_cmd = [sys.executable, "-m", "pytest", "-q", "tests/test_public_alpha_http_flow.py"]
        result_alpha = subprocess.run(alpha_cmd, cwd=ROOT)
        if result_alpha.returncode != 0:
            print("[FAIL] Public Alpha HTTP flow test failed")
            return result_alpha.returncode

        # 1.3) HTTP idempotency core test (KROK 15)
        print("[1.3/4] Running HTTP idempotency core test (KROK 15)...")
        idem_cmd = [sys.executable, "-m", "pytest", "-q", "tests/test_http_idempotency_core.py"]
        result_idem = subprocess.run(idem_cmd, cwd=ROOT)
        if result_idem.returncode != 0:
            print("[FAIL] HTTP idempotency core test failed")
            return result_idem.returncode

        # 1.4) PvP newbie shield and cooldown test (KROK 16)
        print("[1.4/5] Running PvP newbie shield and cooldown test (KROK 16)...")
        pvp_cmd = [sys.executable, "-m", "pytest", "-q", "tests/test_pvp_newbie_and_cooldown.py"]
        result_pvp = subprocess.run(pvp_cmd, cwd=ROOT)
        if result_pvp.returncode != 0:
            print("[FAIL] PvP newbie shield and cooldown test failed")
            return result_pvp.returncode

        # 1.5) Two-player playtest logic test (KROK 38)
        print("[1.5/5] Running two-player playtest logic test (KROK 38)...")
        playtest_cmd = [sys.executable, "-m", "pytest", "-q", "tests/test_two_player_playtest_logic.py"]
        result_playtest = subprocess.run(playtest_cmd, cwd=ROOT)
        if result_playtest.returncode != 0:
            print("[FAIL] Two-player playtest logic test failed")
            return result_playtest.returncode
        
        # KROK 52: 10-minute play simulation gate
        printtest_cmd = [sys.executable, "-m", "pytest", "-q", "tests/test_play_10min_sim.py"]
        result_10min = subprocess.run(printtest_cmd, cwd=ROOT)
        if result_10min.returncode != 0:
            print("[FAIL] 10-minute play simulation test failed")
            return result_10min.returncode
        
        # KROK 55: 15-minute session loop gate
        print("[1.6/6] Running 15-minute session loop test (KROK 55)...")
        session15_cmd = [sys.executable, "-m", "pytest", "-q", "tests/test_play_15min_session_loop.py"]
        result_15min = subprocess.run(session15_cmd, cwd=ROOT)
        if result_15min.returncode != 0:
            print("[FAIL] 15-minute session loop test failed")
            return result_15min.returncode

    steps.append("verify")

    # 1.5) Season rollover gate (optional)
    if args.season:
        print("[1.5/3] Running SEASON gate...")
        from tools.phase6_season_rollover import main as phase6_main

        if not args.season_workdir:
            print("[FAIL] --season-workdir required when --season is set")
            return 2

        season_argv = ["--workdir", args.season_workdir]
        if args.season_dry_run:
            season_argv.append("--dry-run")

        rc = phase6_main(season_argv)
        if rc != 0:
            print("[FAIL] SEASON gate failed")
            return rc
        steps.append("season")

    # 2) Gold snapshot (optional)
    if args.gold:
        print("[2/3] Creating gold snapshot...")
        # Check git availability if snapshot-id not provided
        if not args.snapshot_id:
            try:
                git_check = subprocess.run(
                    ["git", "rev-parse", "--git-dir"],
                    cwd=ROOT,
                    capture_output=True,
                    timeout=5,
                )
                if git_check.returncode != 0:
                    print("[FAIL] --snapshot-id required when not in git repo (determinism requirement)")
                    return 1
            except (OSError, subprocess.TimeoutExpired, subprocess.SubprocessError):
                print("[FAIL] --snapshot-id required when git unavailable (determinism requirement)")
                return 1

        gold_cmd = [sys.executable, "-m", "tools.gold_snapshot"]
        if args.skip_tests:
            gold_cmd.append("--skip-tests")
        if args.snapshot_id:
            gold_cmd.extend(["--snapshot-id", args.snapshot_id])
        result = subprocess.run(gold_cmd, cwd=ROOT)
        if result.returncode != 0:
            print("[FAIL] Gold snapshot failed")
            return 1
        steps.append("gold")

    # 3) Freeze (optional)
    if args.freeze:
        print("[3/3] Freezing world...")
        # Freeze requires workdir
        workdir = os.environ.get("AURION_DATA_DIR")
        if not workdir:
            workdir = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Aurion", "play_data", "game_work")
        workdir_path = Path(workdir)
        if not workdir_path.exists():
            print(f"[FAIL] Workdir not found: {workdir}")
            return 1

        # Repo guard: prevent freezing into repo (would pollute manifest)
        repo_root = ROOT.resolve()
        wd_abs = workdir_path.resolve()
        try:
            wd_abs.relative_to(repo_root)
            print("[FAIL] AURION_DATA_DIR points inside repo. Set it outside repo root.")
            return 1
        except ValueError:
            pass

        world_path = workdir_path / "world.json"
        if not world_path.exists():
            print(f"[FAIL] world.json not found: {world_path}")
            return 1

        # Read and update world.json
        from aurion_core.canonical_json import canonical_dumps

        world = json.loads(world_path.read_text(encoding="utf-8"))
        if not isinstance(world, dict):
            print("[FAIL] world.json is not a dict")
            return 1

        tick = int(world.get("tick") or 0)
        world["frozen"] = True
        world["freeze_reason"] = "phase8_one_button_freeze"
        world["freeze_tick"] = tick

        # Atomic write (os.replace requires string paths)
        tmp_path = world_path.with_suffix(world_path.suffix + ".tmp")
        tmp_path.write_text(canonical_dumps(world) + "\n", encoding="utf-8", newline="\n")
        os.replace(str(tmp_path), str(world_path))

        print(f"[OK] World frozen at tick {tick}")
        steps.append("freeze")

    print(f"[OK] One-button complete: {', '.join(steps)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
