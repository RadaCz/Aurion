from __future__ import annotations

# Deterministic player-belief summary proof.
# Purpose:
#   - Produce a human-readable "what happened" JSON summary that can be surfaced in UI.
#   - No time/random/uuid; fully deterministic given (work_root, seed) and repo code.

import sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Deterministic player-belief summary proof")
    p.add_argument("--work-root", required=True, help="Work root (writes reports/player_belief_summary.json)")
    p.add_argument("--seed", type=int, required=True, help="Deterministic seed")
    return p.parse_args()


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _safe_int(v: Any) -> int:
    try:
        return int(v or 0)
    except (OSError, ValueError, TypeError):
        return 0


def _read_demo_player_ids(game_workdir: Path) -> Tuple[str, str]:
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


def _building_level(game_wd: Path, village_id: str, building: str) -> int:
    vdoc = _read_json(game_wd / "villages.json")
    v = (vdoc.get("villages") or {}).get(village_id) if isinstance(vdoc, dict) else None
    if not isinstance(v, dict):
        return 0
    b = v.get("buildings")
    if not isinstance(b, dict):
        return 0
    return _safe_int(b.get(building) or 0)


def _troop_count(game_wd: Path, village_id: str, unit: str) -> int:
    vdoc = _read_json(game_wd / "villages.json")
    v = (vdoc.get("villages") or {}).get(village_id) if isinstance(vdoc, dict) else None
    if not isinstance(v, dict):
        return 0
    t = v.get("troops")
    if not isinstance(t, dict):
        return 0
    return _safe_int(t.get(unit) or 0)


def _village_resources(game_wd: Path, village_id: str) -> Dict[str, int]:
    vdoc = _read_json(game_wd / "villages.json")
    v = (vdoc.get("villages") or {}).get(village_id) if isinstance(vdoc, dict) else None
    if not isinstance(v, dict):
        return {"wood": 0, "clay": 0, "iron": 0, "food": 0}
    r = v.get("resources")
    if not isinstance(r, dict):
        return {"wood": 0, "clay": 0, "iron": 0, "food": 0}
    return {
        "wood": _safe_int(r.get("wood") or 0),
        "clay": _safe_int(r.get("clay") or 0),
        "iron": _safe_int(r.get("iron") or 0),
        "food": _safe_int(r.get("food") or 0),
    }


def _read_latest_battle_report(game_wd: Path) -> Optional[Dict[str, Any]]:
    reports_dir = game_wd / "reports"
    if not reports_dir.exists() or not reports_dir.is_dir():
        return None
    candidates: List[Path] = []
    for p in sorted(reports_dir.glob("battle_*.json"), key=lambda pp: pp.name):
        candidates.append(p)
    if not candidates:
        return None
    try:
        return _read_json(candidates[-1])
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return None


def _threat_summary_for_player(game_wd: Path, player_id: str) -> Dict[str, Any]:
    world = _read_json(game_wd / "world.json")
    threat = world.get("threat") if isinstance(world, dict) else None
    by_player = {}
    if isinstance(threat, dict):
        bp = threat.get("by_player")
        if isinstance(bp, dict):
            by_player = bp
    raw = _safe_int(by_player.get(str(player_id)) or 0)
    if raw < 0:
        raw = 0
    if raw > 999:
        raw = 999
    # UI target: 0-100 bar (cap).
    capped_100 = raw if raw <= 100 else 100
    return {"raw": int(raw), "capped_100": int(capped_100)}


def generate_player_belief_summary(*, repo_root: Path, work_root: Path, seed: int) -> Path:
    """Generate reports/player_belief_summary.json deterministically.

    This tool intentionally does NOT require a running server. It runs a bounded
    local mini-scenario and emits a compact narrative summary.

    Keys (V1):
      - last_tick: int
      - built: list[str]
      - combat: dict (attacker, defender, winner, loot_total)
      - rewards: list[dict]
      - next_objective: str
      - threat_level: int (0..100) derived from truth (world.threat.by_player)
      - raid_events_count: int
      - player_rewards_total: int
      - ok: bool
    """

    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    game_wd = work_root / ".aurion" / "tmp" / ("belief_workdir_v1_seed_" + str(seed))
    if game_wd.exists():
        shutil.rmtree(game_wd, ignore_errors=True)
    game_wd.parent.mkdir(parents=True, exist_ok=True)

    # Initialize and seed demo.
    contract = init_workdir(str(game_wd))
    seed_demo(str(game_wd))
    run_tick(str(game_wd), contract)

    attacker_id, defender_id = _read_demo_player_ids(game_wd)
    atk_village = _find_primary_village_id(game_wd, attacker_id)
    def_village = _find_primary_village_id(game_wd, defender_id)

    ok = True
    deny_reason: Optional[str] = None

    built: List[str] = []
    rewards: List[Dict[str, Any]] = []
    raid_events_count = 0
    player_rewards_total = 0
    combat_summary: Dict[str, Any] = {
        "attacker_id": str(attacker_id),
        "defender_id": str(defender_id),
        "winner": "UNKNOWN",
        "loot_total": 0,
    }

    if atk_village is None or def_village is None:
        ok = False
        deny_reason = "missing_demo_villages"
    else:
        # Snapshot before.
        pre_lumber = _building_level(game_wd, atk_village, "lumberyard")
        pre_militia = _troop_count(game_wd, atk_village, "militia")
        pre_res = _village_resources(game_wd, atk_village)

        # Action 1: build lumberyard.
        write_command(str(game_wd), attacker_id, "BUILD", {"village_id": atk_village, "building": "lumberyard"}, client_request_id="belief_build_lumberyard")
        for _i in range(30):
            run_tick(str(game_wd), contract)
        post_lumber = _building_level(game_wd, atk_village, "lumberyard")
        if post_lumber > pre_lumber:
            built.append("lumberyard")

        # Action 2: train militia.
        write_command(
            str(game_wd),
            attacker_id,
            "TRAIN",
            {"village_id": atk_village, "unit": "militia", "count": 2},
            client_request_id="belief_train_militia",
        )
        for _i in range(30):
            run_tick(str(game_wd), contract)
        post_militia = _troop_count(game_wd, atk_village, "militia")
        if post_militia > pre_militia:
            built.append("trained_militia")

        # Conflict: raid/attack the other demo village.
        write_command(
            str(game_wd),
            attacker_id,
            "ATTACK",
            {"from_village_id": atk_village, "to_village_id": def_village, "troops": {"militia": 1}},
            client_request_id="belief_attack",
        )
        raid_events_count = 1

        # Resolve (bounded): tick a fixed amount and detect resolution via loot delta OR unit loss.
        loot_total = 0
        conflict_resolved = False
        for _i in range(80):
            run_tick(str(game_wd), contract)
            post_res = _village_resources(game_wd, atk_village)
            loot_total = 0
            for k in ("wood", "clay", "iron", "food"):
                loot_total += max(0, int(post_res.get(k, 0) - pre_res.get(k, 0)))
            militia_now = _troop_count(game_wd, atk_village, "militia")
            if loot_total > 0 or militia_now == 0:
                conflict_resolved = True
                break

        if not conflict_resolved:
            ok = False
            deny_reason = "conflict_not_resolved"
        else:
            combat_summary = {
                "attacker_id": str(attacker_id),
                "defender_id": str(defender_id),
                "winner": "UNKNOWN",
                "loot_total": int(loot_total),
            }
            if loot_total > 0:
                rewards.append({"kind": "loot", "total": int(loot_total)})
                player_rewards_total = int(loot_total)

        # Post resources (for narrative; keep stable ordering/shape).
        post_res2 = _village_resources(game_wd, atk_village)
        if post_res2 != pre_res:
            rewards.append({"kind": "resources_delta", "delta": {k: int(post_res2[k] - pre_res.get(k, 0)) for k in sorted(post_res2.keys())}})

    # Threat derived from truth (world.json) for attacker.
    threat_info = _threat_summary_for_player(game_wd, attacker_id)
    threat_level = int(threat_info["capped_100"])

    # Determine last tick.
    world = _read_json(game_wd / "world.json")
    last_tick = _safe_int(world.get("tick") if isinstance(world, dict) else 0)

    # Next objective: keep simple and human-readable.
    next_objective = "Build/Upgrade Farm"

    report: Dict[str, Any] = {
        "schema": "player_belief_summary_v1",
        "ok": bool(ok),
        "reason": "" if bool(ok) else str(deny_reason or ""),
        "seed": int(seed),
        "last_tick": int(last_tick),
        "built": list(built),
        "combat": dict(combat_summary),
        "rewards": list(rewards),
        "next_objective": str(next_objective),
        "threat_level": int(threat_level),
        "raid_events_count": int(raid_events_count),
        "player_rewards_total": int(player_rewards_total),
    }
    if deny_reason is not None:
        report["deny_reason"] = str(deny_reason)

    out = reports_dir / "player_belief_summary.json"
    out.write_text(canonical_dumps(report), encoding="utf-8")
    return out


def main() -> int:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(args.work_root).resolve()
    generate_player_belief_summary(repo_root=repo_root, work_root=work_root, seed=int(args.seed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
