from __future__ import annotations

# When executed as a script (python tools/game_loop_10min_proof.py), sys.path[0]
# points to the tools/ directory. Ensure repo root is on sys.path so imports
# like aurion_core.* and game.* resolve deterministically.
import sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Deterministic 10min loop proof (mini scenario w/ conflict + reward)")
    p.add_argument("--work-root", required=True, help="Work root (writes reports/game_loop_10min_proof.json)")
    p.add_argument("--seed", type=int, required=True, help="Deterministic seed")
    return p.parse_args()


def _read_json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def _read_demo_player_ids(game_workdir: Path) -> Tuple[str, str]:
    """Return (attacker_id, defender_id) from players.json, sorted for determinism."""
    players_path = game_workdir / "players.json"
    if not players_path.exists():
        raise FileNotFoundError(f"players.json not found in {game_workdir}")

    obj = _read_json(players_path)
    players = obj.get("players") if isinstance(obj, dict) else None
    if not isinstance(players, dict) or not players:
        raise ValueError("players.json missing 'players' dict")

    ids = sorted(str(k) for k in players.keys())
    if len(ids) < 2:
        raise ValueError("demo seed requires >=2 players")
    return str(ids[0]), str(ids[1])


def _find_primary_village_id(game_wd: Path, player_id: str) -> Optional[str]:
    vdoc = _read_json(game_wd / "villages.json")
    villages = vdoc.get("villages") if isinstance(vdoc, dict) else None
    if not isinstance(villages, dict):
        return None
    for vid, v in sorted(villages.items(), key=lambda kv: str(kv[0])):
        if isinstance(v, dict) and str(v.get("owner_id") or "") == str(player_id):
            return str(vid)
    return None


def _village_resources(game_wd: Path, village_id: str) -> Dict[str, int]:
    vdoc = _read_json(game_wd / "villages.json")
    v = (vdoc.get("villages") or {}).get(village_id) if isinstance(vdoc, dict) else None
    if not isinstance(v, dict):
        return {"wood": 0, "clay": 0, "iron": 0, "food": 0}
    r = v.get("resources")
    if not isinstance(r, dict):
        return {"wood": 0, "clay": 0, "iron": 0, "food": 0}
    out: Dict[str, int] = {}
    for k in ("wood", "clay", "iron", "food"):
        out[k] = int(r.get(k) or 0)
    return out


def _troop_count(game_wd: Path, village_id: str, unit: str) -> int:
    vdoc = _read_json(game_wd / "villages.json")
    v = (vdoc.get("villages") or {}).get(village_id) if isinstance(vdoc, dict) else None
    if not isinstance(v, dict):
        return 0
    troops = v.get("troops")
    if not isinstance(troops, dict):
        return 0
    return int(troops.get(unit) or 0)


def _building_level(game_wd: Path, village_id: str, building: str) -> int:
    vdoc = _read_json(game_wd / "villages.json")
    v = (vdoc.get("villages") or {}).get(village_id) if isinstance(vdoc, dict) else None
    if not isinstance(v, dict):
        return 0
    buildings = v.get("buildings")
    if not isinstance(buildings, dict):
        return 0
    return int(buildings.get(building) or 0)


def generate_game_loop_10min_proof(*, repo_root: Path, work_root: Path, seed: int) -> Path:
    """Run a deterministic ~10min loop proof and write a report.

    Scenario (bounded, no time):
      - init world
      - seed demo players (tg_1, tg_2)
      - 2 actions: BUILD lumberyard, TRAIN militia
      - 1 conflict/event: ATTACK other demo village
      - reward: loot gained (resources delta)
      - next objective: BUILD farm
    """

    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    game_wd = work_root / ".aurion" / "tmp" / "loop_10min_workdir_v1"
    if game_wd.exists():
        shutil.rmtree(game_wd)
    game_wd.mkdir(parents=True, exist_ok=True)

    init_workdir(str(game_wd), seed=seed, season_length_ticks=60)
    seed_demo(str(game_wd))

    attacker_id, defender_id = _read_demo_player_ids(game_wd)

    contract = str((repo_root / "game" / "contracts" / "game_contract_v0.json").resolve())

    # Process initial commands/state.
    run_tick(str(game_wd), contract)

    atk_village = _find_primary_village_id(game_wd, attacker_id)
    def_village = _find_primary_village_id(game_wd, defender_id)

    ok = False
    deny_reason: Optional[str] = None
    ticks_ran = 0

    pressure_event_triggered = False
    combat_resolved = False
    reward_granted = False
    loot_total_last = 0

    if atk_village is None or def_village is None:
        deny_reason = "missing_demo_villages"
    else:
        # Action 1: build a lumberyard.
        write_command(
            str(game_wd),
            attacker_id,
            "BUILD",
            {"village_id": atk_village, "building": "lumberyard"},
            client_request_id="loop10_build_lumberyard",
        )

        # Action 2: train militia (1).
        write_command(
            str(game_wd),
            attacker_id,
            "TRAIN",
            {"village_id": atk_village, "unit": "militia", "count": 1},
            client_request_id="loop10_train_militia_1",
        )

        # Run bounded ticks until action completion.
        for _ in range(60):
            run_tick(str(game_wd), contract)
            ticks_ran += 1
            if _building_level(game_wd, atk_village, "lumberyard") >= 1 and _troop_count(game_wd, atk_village, "militia") >= 1:
                break

        if _troop_count(game_wd, atk_village, "militia") < 1:
            deny_reason = "train_not_completed"
        elif _building_level(game_wd, atk_village, "lumberyard") < 1:
            deny_reason = "build_not_completed"
        else:
            # Snapshot resources before conflict.
            before_atk = _village_resources(game_wd, atk_village)

            # Pressure event: attack other demo village with 1 militia.
            write_command(
                str(game_wd),
                attacker_id,
                "ATTACK",
                {"from_village_id": atk_village, "to_village_id": def_village, "troops": {"militia": 1}},
                client_request_id="loop10_attack_1",
            )
            pressure_event_triggered = True

            # Run bounded ticks until attack resolves (resource delta or unit loss).
            conflict_resolved = False
            for _ in range(80):
                run_tick(str(game_wd), contract)
                ticks_ran += 1
                after_atk = _village_resources(game_wd, atk_village)
                # Reward heuristic: any positive net resource change in stockpile.
                loot_total = sum(max(0, int(after_atk.get(k, 0) - before_atk.get(k, 0))) for k in ("wood", "clay", "iron", "food"))
                loot_total_last = int(loot_total)
                # Also allow battle resolution w/ casualties but zero loot.
                militia_now = _troop_count(game_wd, atk_village, "militia")
                if loot_total > 0 or militia_now == 0:
                    conflict_resolved = True
                    break

            if not conflict_resolved:
                deny_reason = "conflict_not_resolved"
            else:
                combat_resolved = True
                reward_granted = loot_total_last > 0
                # Next objective: build a farm after the conflict.
                write_command(
                    str(game_wd),
                    attacker_id,
                    "BUILD",
                    {"village_id": atk_village, "building": "farm"},
                    client_request_id="loop10_build_farm",
                )

                for _ in range(80):
                    run_tick(str(game_wd), contract)
                    ticks_ran += 1
                    if _building_level(game_wd, atk_village, "farm") >= 1:
                        ok = True
                        break

                if not ok:
                    deny_reason = "next_objective_not_completed"

    report: Dict[str, Any] = {
        "schema": "game_loop_10min_proof_v1",
        "ok": bool(ok),
        "reason": "" if bool(ok) else str(deny_reason or ""),
        "seed": int(seed),
        "ticks_ran": int(ticks_ran),
        "pressure_event_triggered": bool(pressure_event_triggered),
        "combat_resolved": bool(combat_resolved),
        "reward_granted": bool(reward_granted),
        "loot_total": int(loot_total_last),
    }
    if atk_village is not None:
        report["attacker_village_id"] = str(atk_village)
    if def_village is not None:
        report["defender_village_id"] = str(def_village)
    report["attacker_id"] = str(attacker_id)
    report["defender_id"] = str(defender_id)

    if deny_reason is not None:
        report["deny_reason"] = str(deny_reason)

    out = reports_dir / "game_loop_10min_proof.json"
    out.write_text(canonical_dumps(report), encoding="utf-8")
    return out


def main() -> int:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(args.work_root).resolve()
    generate_game_loop_10min_proof(repo_root=repo_root, work_root=work_root, seed=int(args.seed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
