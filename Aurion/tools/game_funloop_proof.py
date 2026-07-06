from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Deterministic 60s fun-loop proof (E2E mini scenario)")
    p.add_argument("--work-root", required=True, help="Work root (writes reports/game_funloop_proof.json)")
    p.add_argument("--seed", type=int, required=True, help="Deterministic seed")
    return p.parse_args()


def _read_demo_player_id(game_workdir: Path) -> str:
    """Return the first player id from players.json (sorted for determinism)."""
    players_path = game_workdir / "players.json"
    if not players_path.exists():
        raise FileNotFoundError(f"players.json not found in {game_workdir}")

    obj = json.loads(players_path.read_text(encoding="utf-8"))
    players = obj.get("players") if isinstance(obj, dict) else None
    if not isinstance(players, dict) or not players:
        raise ValueError("players.json missing 'players' dict")

    pid = sorted(players.keys())[0]
    return str(pid)


def generate_game_funloop_proof(*, repo_root: Path, work_root: Path, seed: int) -> Path:
    """Run a minimal deterministic game scenario and write a proof report.

    Scenario:
      - init workdir
      - seed demo player
      - submit one BUILD command
      - run ticks until build completes (bounded)
      - emit canonical report under work_root/reports
    """

    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    # Use a stable internal game workdir under work_root.
    game_wd = work_root / ".aurion" / "tmp" / "funloop_workdir_v1"
    if game_wd.exists():
        shutil.rmtree(game_wd)
    game_wd.mkdir(parents=True, exist_ok=True)

    # Init deterministic world.
    init_workdir(str(game_wd), seed=seed, season_length_ticks=30)

    # Deterministic demo seed.
    seed_demo(str(game_wd))
    player_id = _read_demo_player_id(game_wd)

    # Process initial commands/state.
    contract = str((repo_root / "game" / "contracts" / "game_contract_v0.json").resolve())
    run_tick(str(game_wd), contract)

    # Discover the player's village id deterministically.
    # Canonical storage for villages in the MVP is villages.json (not embedded in world.json).
    vdoc = json.loads((game_wd / "villages.json").read_text(encoding="utf-8"))
    villages = vdoc.get("villages") if isinstance(vdoc, dict) else None
    village_id: Optional[str] = None
    if isinstance(villages, dict):
        for vid, v in sorted(villages.items()):
            if isinstance(v, dict) and v.get("owner_id") == player_id:
                village_id = str(vid)
                break

    ok = False
    reason: str = ""
    building = "lumberyard"
    ticks_ran = 0

    if village_id is None:
        reason = "missing_village"
    else:
        # One deterministic action: BUILD a basic resource building.
        write_command(
            str(game_wd),
            player_id,
            "BUILD",
            {"village_id": village_id, "building": building},
            client_request_id="funloop_build_1",
        )

        # Run bounded ticks until build lands.
        for _ in range(25):
            run_tick(str(game_wd), contract)
            ticks_ran += 1

            vdoc2 = json.loads((game_wd / "villages.json").read_text(encoding="utf-8"))
            v = (vdoc2.get("villages") or {}).get(village_id) if isinstance(vdoc2, dict) else None
            if isinstance(v, dict):
                buildings = v.get("buildings")
                if isinstance(buildings, dict):
                    lvl = buildings.get(building)
                    if isinstance(lvl, int) and lvl >= 1:
                        ok = True
                        break

        if not ok:
            reason = "build_not_completed"

    report: Dict[str, Any] = {
        "schema": "game_funloop_proof_v1",
        "ok": bool(ok),
        "reason": str(reason),
        "seed": int(seed),
        "player_id": str(player_id),
        "building": str(building),
        "ticks_ran": int(ticks_ran),
    }
    if not ok and reason:
        report["deny_reason"] = str(reason)

    out = reports_dir / "game_funloop_proof.json"
    out.write_text(canonical_dumps(report), encoding="utf-8")
    return out


def main() -> int:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(args.work_root).resolve()
    generate_game_funloop_proof(repo_root=repo_root, work_root=work_root, seed=int(args.seed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
