"""Release readiness gate (Phase 6).

This is a lightweight, deterministic gate intended to fail-closed on missing
core capabilities. It does not run long simulations by default.

Checks
  - TRUTH API importable
  - determinism replay tool importable
  - Phase 2.1 and Phase 3.1 entrypoints present
  - optional: run a short determinism replay if --workdir is provided

Exit codes
  0 OK
  2 bad inputs
  3 gate failure
  4 execution failure
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default="", help="optional workdir for replay proof")
    ap.add_argument("--ticks", type=int, default=3)
    args = ap.parse_args()

    failures: list[str] = []

    # Phase 1: TRUTH API must exist.
    try:
        import aurion_core.truth_api  # noqa: F401
    except (ImportError, ModuleNotFoundError) as e:
        failures.append(f"missing_truth_api:{e}")

    # Phase 2.2: determinism replay tool must exist.
    try:
        import tools.determinism_replay  # noqa: F401
    except (ImportError, ModuleNotFoundError) as e:
        failures.append(f"missing_determinism_replay:{e}")

    # Phase 2.1 / 3.1 scripts must exist.
    root = Path(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
    for fn in ("PHASE2_1_NPC_ONLY.cmd", "DEMO_NEW_PLAYER_60S.cmd"):
        if not (root / fn).exists():
            failures.append(f"missing_script:{fn}")

    if failures:
        print("FAIL", " ".join(failures), file=sys.stderr)
        return 3

    wd = str(args.workdir or "").strip()
    if wd:
        # If this workdir declares production DAO mode, enforce constitution/delay config.
        try:
            from game.mvp.world_config import load_world_config

            cfg = load_world_config(wd)
            profile = str(cfg.get("profile") or "") if isinstance(cfg, dict) else ""
            dao = cfg.get("dao") if isinstance(cfg, dict) else {}
            prod = False
            if profile == "main_world":
                prod = True
            if isinstance(dao, dict) and bool(dao.get("production_mode")):
                prod = True

            if prod:
                req = {
                    "enforce_constitution": True,
                    "enforce_delay_window": True,
                    "require_next_season": True,
                }
                for k, v in sorted(req.items()):
                    if bool(dao.get(k)) != bool(v):
                        failures.append(f"dao_prod_missing:{k}")
                try:
                    if int(dao.get("enact_delay_ticks") or 0) <= 0:
                        failures.append("dao_prod_missing:enact_delay_ticks")
                except (ValueError, TypeError):
                    failures.append("dao_prod_missing:enact_delay_ticks")

            # main_world: hard-required knobs must be present and ON.
            if profile == "main_world":
                pve = cfg.get("pve") if isinstance(cfg.get("pve"), dict) else {}
                if not (isinstance(pve, dict) and bool(pve.get("dd_mode"))):
                    failures.append("main_world_missing:pve.dd_mode")
                if not (isinstance(pve, dict) and bool(pve.get("require_dungeon_key"))):
                    failures.append("main_world_missing:pve.require_dungeon_key")
                if not (isinstance(pve, dict) and bool(pve.get("hero_lock_enabled"))):
                    failures.append("main_world_missing:pve.hero_lock_enabled")
                if not (isinstance(pve, dict) and bool(pve.get("dungeon_rewards_use_items"))):
                    failures.append("main_world_missing:pve.dungeon_rewards_use_items")
                try:
                    if int((pve or {}).get("injury_ticks") or 0) <= 0:
                        failures.append("main_world_missing:pve.injury_ticks")
                except (ValueError, TypeError):
                    failures.append("main_world_missing:pve.injury_ticks")

                conflict = cfg.get("conflict") if isinstance(cfg.get("conflict"), dict) else {}
                stagnation = conflict.get("stagnation") if isinstance(conflict.get("stagnation"), dict) else {}
                region_tax = conflict.get("region_tax") if isinstance(conflict.get("region_tax"), dict) else {}
                upkeep = conflict.get("upkeep") if isinstance(conflict.get("upkeep"), dict) else {}
                if not (isinstance(stagnation, dict) and bool(stagnation.get("enabled"))):
                    failures.append("main_world_missing:conflict.stagnation.enabled")
                if not (isinstance(region_tax, dict) and bool(region_tax.get("enabled"))):
                    failures.append("main_world_missing:conflict.region_tax.enabled")
                if not (isinstance(upkeep, dict) and bool(upkeep.get("enabled"))):
                    failures.append("main_world_missing:conflict.upkeep.enabled")

                wallet = cfg.get("wallet") if isinstance(cfg.get("wallet"), dict) else {}
                if bool((wallet or {}).get("allow_negative")):
                    failures.append("main_world_missing:wallet.allow_negative_false")
                sinks = (wallet or {}).get("sink_accounts")
                if not (isinstance(sinks, list) and [str(x) for x in sinks if str(x)]):
                    failures.append("main_world_missing:wallet.sink_accounts")

                im = cfg.get("item_market") if isinstance(cfg.get("item_market"), dict) else {}
                try:
                    if int((im or {}).get("max_trades_per_pair_per_day") or 0) <= 0:
                        failures.append("main_world_missing:item_market.max_trades_per_pair_per_day")
                except (ValueError, TypeError):
                    failures.append("main_world_missing:item_market.max_trades_per_pair_per_day")
        except (ImportError, ModuleNotFoundError, OSError, ValueError, TypeError, KeyError):
            # Fail-closed: if config cannot be loaded in production mode, fail gate.
            failures.append("dao_prod_config_unreadable")

        if failures:
            print("FAIL", " ".join(failures), file=sys.stderr)
            return 3

        # Run short replay proof.
        from tools.determinism_replay import main as replay_main

        # replay_main parses sys.argv; overwrite deterministically.
        sys.argv = ["determinism_replay", "--workdir", wd, "--ticks", str(int(args.ticks))]
        rc = int(replay_main())
        if rc != 0:
            return 3

        # Run truth verification checks
        try:
            from game.mvp.truth_verification import verify_canonical_serialization, verify_patch_replay
            
            # Check canonical serialization
            canonical_result = verify_canonical_serialization(wd)
            if not canonical_result.get("ok"):
                violations = canonical_result.get("violations", [])
                for v in violations:
                    failures.append(f"canonical_violation:{v.get('file')}:{v.get('reason')}")
            
            # Check patch replay
            patch_result = verify_patch_replay(wd)
            if patch_result.get("nondeterminism_detected"):
                replay_results = patch_result.get("replay_results", [])
                for r in replay_results:
                    if not r.get("ok"):
                        failures.append(f"patch_replay_failed:{r.get('patch_id')}:{r.get('error', 'unknown')}")
        except (ImportError, ModuleNotFoundError, OSError, ValueError, TypeError, KeyError) as e:
            failures.append(f"truth_verification_error:{e}")

    # Public release bundle smoke gate: check that release bundle can be created
    try:
        repo_root = Path(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
        studio_out = repo_root / "studio" / "out"
        
        # Check that studio/out directories exist (or can be created)
        for subdir in ["orders", "demo", "full", "manifest"]:
            d = studio_out / subdir
            try:
                d.mkdir(parents=True, exist_ok=True)
            except (OSError, ValueError, TypeError) as e:
                failures.append(f"release_bundle_dir_failed:{subdir}:{e}")
        
        # Check that studio can export bundles (minimal smoke test)
        try:
            from studio.api import list_orders, latest_run, export_run_bundle
            # Just verify imports work - actual bundle creation requires workdir
        except (ImportError, ModuleNotFoundError) as e:
            failures.append(f"release_bundle_import_failed:{e}")
    except (OSError, ValueError, TypeError, KeyError) as e:
        failures.append(f"release_bundle_smoke_failed:{e}")

    if failures:
        print("FAIL", " ".join(failures), file=sys.stderr)
        return 3

    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
