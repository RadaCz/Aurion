from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from aurion_core.canonical_json import canonical_hash


def _as_int_nonneg(x: Any, default: int) -> int:
    if isinstance(x, bool):
        return int(default) if int(default) >= 0 else 0
    if isinstance(x, int):
        return int(x) if int(x) >= 0 else 0
    if isinstance(x, str) and x.strip().isdigit():
        return int(x)
    return int(default) if int(default) >= 0 else 0


def _as_str(x: Any, default: str) -> str:
    if isinstance(x, str):
        return x
    return str(default)


def _norm_relpath(p: Path) -> str:
    return "/".join(p.parts)


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_ops_hash(*, ops_dir: Path, filename: str) -> str:
    p = ops_dir / filename
    if not p.exists():
        return ""
    obj = _read_json(p)
    if isinstance(obj, dict) and isinstance(obj.get("hash"), str):
        return str(obj.get("hash") or "")
    return ""


def _compute_allocations(
    *,
    export: Dict[str, Any],
    units_winner: int,
    units_runner_up: int,
    top_n: int,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Return allocations list + summary (both deterministic)."""
    victory = export.get("victory") if isinstance(export.get("victory"), dict) else {}
    mode = _as_str(victory.get("mode"), "")
    winner = victory.get("winner") if isinstance(victory.get("winner"), dict) else {}

    allocs: List[Dict[str, Any]] = []
    summary: Dict[str, Any] = {"mode": mode, "units_winner": int(units_winner), "units_runner_up": int(units_runner_up), "top_n": int(top_n)}

    def _push(kind: str, key: str, units: int, reason: str) -> None:
        if not key:
            return
        allocs.append({"kind": kind, "key": key, "units": int(units), "reason": reason})

    if mode in ("alliance_score", "conquest_tiles_alliance", "season_points_alliance"):
        tag = _as_str(winner.get("tag"), "")
        _push("alliance", tag, units_winner, "winner")

        topa = export.get("scores", {}).get("top_alliances") if isinstance(export.get("scores"), dict) else None
        if isinstance(topa, list):
            tags: List[str] = []
            for row in topa:
                if not isinstance(row, dict):
                    continue
                t = _as_str(row.get("tag"), "")
                if t:
                    tags.append(t)
            # runner-up: first tag that is not winner
            ru = ""
            for t in tags:
                if t and t != tag:
                    ru = t
                    break
            _push("alliance", ru, units_runner_up, "runner_up")

            # optional top_n leaderboard units (excluding winner + runner-up)
            if int(top_n) > 0:
                extra_units = 1
                seen = set([tag, ru])
                cnt = 0
                for t in tags:
                    if not t or t in seen:
                        continue
                    _push("alliance", t, extra_units, "top_n")
                    seen.add(t)
                    cnt += 1
                    if cnt >= int(top_n):
                        break

        summary["winner_alliance"] = tag
        return allocs, summary

    # player-based victory
    pid = _as_str(winner.get("player_id"), "")
    _push("player", pid, units_winner, "winner")
    topp = export.get("scores", {}).get("top_players") if isinstance(export.get("scores"), dict) else None
    if isinstance(topp, list):
        pids: List[str] = []
        for row in topp:
            if not isinstance(row, dict):
                continue
            p = _as_str(row.get("player_id"), "")
            if p:
                pids.append(p)
        ru = ""
        for p in pids:
            if p and p != pid:
                ru = p
                break
        _push("player", ru, units_runner_up, "runner_up")
        if int(top_n) > 0:
            extra_units = 1
            seen = set([pid, ru])
            cnt = 0
            for p in pids:
                if not p or p in seen:
                    continue
                _push("player", p, extra_units, "top_n")
                seen.add(p)
                cnt += 1
                if cnt >= int(top_n):
                    break

    summary["winner_player_id"] = pid
    return allocs, summary


def build_p2e_payout_snapshot_v1(
    *,
    workdir: str,
    export: Dict[str, Any],
    season_lock_hash: str,
    constitution_hash: str,
    tick: int,
) -> Dict[str, Any]:
    wd = Path(workdir)
    world = _read_json(wd / "world.json")
    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    sid = _as_str(season.get("season_id"), "S1") or "S1"

    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    units_winner = _as_int_nonneg(params.get("p2e_payout_units_winner"), 1000)
    units_runner_up = _as_int_nonneg(params.get("p2e_payout_units_runner_up"), 300)
    top_n = _as_int_nonneg(params.get("p2e_payout_top_n"), 0)

    allocs, summary = _compute_allocations(
        export=export,
        units_winner=int(units_winner),
        units_runner_up=int(units_runner_up),
        top_n=int(top_n),
    )

    # Deterministic ordering.
    allocs_sorted = sorted(allocs, key=lambda a: (str(a.get("kind") or ""), str(a.get("key") or ""), str(a.get("reason") or "")))
    total_units = 0
    for a in allocs_sorted:
        total_units += int(a.get("units") or 0)

    return {
        "schema": "p2e_payout_snapshot_v1",
        "season_id": sid,
        "snapshot_tick": int(tick),
        "anchors": {
            "season_lock_hash": str(season_lock_hash),
            "constitution_hash": str(constitution_hash),
            "season_end_export_hash": str(canonical_hash(export)),
        },
        "summary": summary,
        "allocations": allocs_sorted,
        "totals": {"allocation_units_total": int(total_units)},
    }


def write_p2e_payout_snapshot_v1(
    *,
    workdir: str,
    export: Dict[str, Any],
    tick: int,
    write_json,
) -> Optional[Dict[str, Any]]:
    wd = Path(workdir)
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    world = _read_json(wd / "world.json")
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    enabled = int(params.get("p2e_payout_enabled") or 0)
    if enabled != 1:
        return None

    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    sid = _as_str(season.get("season_id"), "S1") or "S1"

    # Fail-closed: payout requires season lock proof.
    lock_hash = _load_ops_hash(ops_dir=ops, filename=f"season_lock_proof_{sid}.json")
    if not lock_hash:
        raise AssertionError("P2E_PAYOUT_MISSING_SEASON_LOCK_PROOF")

    constitution_hash = _load_ops_hash(ops_dir=ops, filename=f"constitution_snapshot_proof_{sid}.json")

    snap = build_p2e_payout_snapshot_v1(
        workdir=workdir,
        export=export,
        season_lock_hash=str(lock_hash),
        constitution_hash=str(constitution_hash),
        tick=int(tick),
    )
    snap_hash = canonical_hash(snap)

    snap_path = ops / f"p2e_payout_snapshot_{sid}_v1.json"
    proof_path = ops / f"p2e_payout_snapshot_proof_{sid}_v1.json"
    write_json(snap_path, snap)
    write_json(proof_path, {"schema": "p2e_payout_snapshot_proof_v1", "season_id": sid, "hash": str(snap_hash)})
    return snap
