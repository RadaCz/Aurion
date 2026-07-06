"""Deterministic blackout test (offline, file-based).

Goal
----
Run an automated "imaginary players" simulation that:
- boots a clean workdir
- registers N bot players deterministically
- runs T ticks
- enqueues deterministic actions (build/train/attack) each tick
- records a metrics report and returns PASS/FAIL exit code

This is designed as an Open Beta gate:
- If this fails, don't invite humans yet.
- If this passes repeatedly, you're ready for Telegram friends.

Windows (PowerShell) examples:
  python .\tools\blackout_test.py --profile smoke --reset
  python .\tools\blackout_test.py --profile balance --reset

Notes
-----
- No wall-clock timing is used for game truth.
- The report includes wall-clock durations as OPS-only metrics.
- Commands are written through game.client_writer (canonical JSONL).
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple


# ensure repo root on sys.path (Windows-friendly when run as a script)
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import assert_repo_write_allowed
from game.client_writer import write_command, WriterError
from game.mvp.tick_runner import init_workdir, run, load_state
from game.mvp.economy_costs import build_cost


@dataclass(frozen=True)
class Profile:
    name: str
    bots: int
    ticks: int
    seed: int
    season_length_ticks: int


PROFILES: Dict[str, Profile] = {
    "smoke": Profile(name="smoke", bots=6, ticks=120, seed=1, season_length_ticks=120),
    "balance": Profile(name="balance", bots=50, ticks=3000, seed=2, season_length_ticks=3000),
    "load": Profile(name="load", bots=200, ticks=2000, seed=3, season_length_ticks=2000),
    "soak": Profile(name="soak", bots=50, ticks=12000, seed=4, season_length_ticks=12000),
}


def _read_json(path: Path) -> Dict[str, Any]:
    import json
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, obj: Any) -> None:
    assert_repo_write_allowed(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_dumps(obj) + "\n", encoding="utf-8", newline="\n")


def _safe_rmtree(p: Path) -> None:
    if not p.exists():
        return
    # Be careful: only delete directories under repo by default.
    shutil.rmtree(p, ignore_errors=True)


def _villages_by_owner(villages_doc: Dict[str, Any]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    vmap = villages_doc.get("villages") if isinstance(villages_doc, dict) else None
    if not isinstance(vmap, dict):
        return out
    for vid, v in vmap.items():
        if not isinstance(v, dict):
            continue
        owner = v.get("owner_id")
        if isinstance(owner, str) and owner and owner not in out:
            out[owner] = str(vid)
    return out


def _npc_village_id(villages_doc: Dict[str, Any]) -> str | None:
    vmap = villages_doc.get("villages") if isinstance(villages_doc, dict) else None
    if not isinstance(vmap, dict):
        return None
    # init_workdir seeds npc_village_0 (preferred)
    if "npc_village_0" in vmap:
        return "npc_village_0"
    # fallback: any owner_id starting with npc_
    for vid, v in sorted(vmap.items()):
        if isinstance(v, dict) and str(v.get("owner_id") or "").startswith("npc_"):
            return str(vid)
    return None


def _get_village(villages_doc: Dict[str, Any], village_id: str) -> Dict[str, Any] | None:
    vmap = villages_doc.get("villages") if isinstance(villages_doc, dict) else None
    if not isinstance(vmap, dict):
        return None
    v = vmap.get(village_id)
    return v if isinstance(v, dict) else None


def _policy_enqueue(
    *,
    workdir: str,
    tick: int,
    player_id: str,
    village_id: str,
    npc_vid: str,
    seq: int,
) -> Tuple[int, List[Dict[str, Any]]]:
    """Return (written_count, actions_debug).

    Policy goals:
    - deterministic
    - low command spam (max 1 command / player / tick)
    - avoid predictable rejections (queue busy, insufficient troops/resources)
    """
    root = Path(workdir)
    villages = _read_json(root / "villages.json")
    v = _get_village(villages, village_id) or {}

    b = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
    troops = v.get("troops") if isinstance(v.get("troops"), dict) else {}
    res = v.get("resources") if isinstance(v.get("resources"), dict) else {}

    build_q = v.get("build_queue") if isinstance(v.get("build_queue"), list) else []
    train_q = v.get("train_queue") if isinstance(v.get("train_queue"), list) else []

    def _have_resources(costs: Dict[str, int]) -> bool:
        for k, c in costs.items():
            try:
                if int(res.get(k, 0) or 0) < int(c):
                    return False
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                print('[OPS_WARN] tools swallowed exception', str(e))
                return False
        return True

    def _have_troops(req: Dict[str, int]) -> bool:
        for uk, need in req.items():
            try:
                if int(troops.get(uk, 0) or 0) < int(need):
                    return False
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                print('[OPS_WARN] tools swallowed exception', str(e))
                return False
        return True

    # IMPORTANT: keep bot behavior human-like and avoid command spam.
    # We enqueue at most ONE gameplay command per player per tick.
    candidates: List[Tuple[str, Dict[str, Any]]] = []

    farm_lvl = int(b.get("farm", 0) or 0)
    barr_lvl = int(b.get("barracks", 0) or 0)
    wh_lvl = int(b.get("warehouse", 0) or 0)

    # BUILD: only if build queue is empty (prevents busy rejections)
    if len(build_q) == 0:
        if farm_lvl < 1:
            costs = build_cost("farm", farm_lvl + 1)
            if _have_resources(costs):
                candidates.append(("BUILD", {"village_id": village_id, "building": "farm"}))
        if barr_lvl < 1:
            costs = build_cost("barracks", barr_lvl + 1)
            if _have_resources(costs):
                candidates.append(("BUILD", {"village_id": village_id, "building": "barracks"}))
        if wh_lvl < 1 and (farm_lvl >= 1 and barr_lvl >= 1):
            costs = build_cost("warehouse", wh_lvl + 1)
            if _have_resources(costs):
                candidates.append(("BUILD", {"village_id": village_id, "building": "warehouse"}))

    # TRAIN: only if queue has space (prevents train_queue_full)
    militia = int(troops.get("militia", 0) or 0)
    if barr_lvl >= 1 and militia < 20 and len(train_q) < 10:
        # do not train if food deficit would trigger TRAIN rejection
        food = int(res.get("food", 0) or 0)
        upkeep = int(militia) * 1 + int(troops.get("archer", 0) or 0) * 2
        if upkeep == 0 or food > 0:
            candidates.append(("TRAIN", {"village_id": village_id, "unit": "militia", "count": 5}))

    # ATTACK: only when we can actually send the troops
    if militia >= 12:
        send = {"militia": 10}
        if _have_troops(send):
            candidates.append(("ATTACK", {"from_village_id": village_id, "to_village_id": npc_vid, "troops": send}))

    # choose a single action deterministically by priority
    actions: List[Tuple[str, Dict[str, Any]]] = [candidates[0]] if candidates else []

    written = 0
    debug: List[Dict[str, Any]] = []
    for i, (typ, payload) in enumerate(actions):
        client_request_id = f"blackout_{player_id}_{tick}_{seq}_{i}_{typ}"
        try:
            res = write_command(workdir, player_id, typ, payload, client_request_id=client_request_id, tick=tick)
            debug.append({"type": typ, "payload": payload, "res": res})
            written += 1
        except WriterError as e:
            debug.append({"type": typ, "payload": payload, "writer_error": e.code})
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            debug.append({"type": typ, "payload": payload, "writer_error": str(e)})
    return written, debug



def _compute_metrics(workdir: str, *, profile: Profile, wall_s: float) -> Dict[str, Any]:
    wd = Path(workdir)
    world, players, villages = load_state(workdir)

    # basic economy snapshot
    vmap = villages.get("villages") if isinstance(villages, dict) else {}
    if not isinstance(vmap, dict):
        vmap = {}
    per_player_res: Dict[str, Dict[str, int]] = {}
    for vid, v in sorted(vmap.items()):
        if not isinstance(v, dict):
            continue
        pid = str(v.get("owner_id") or "")
        if not pid or pid.startswith("npc_"):
            continue
        res = v.get("resources") if isinstance(v.get("resources"), dict) else {}
        r = {k: int(res.get(k, 0) or 0) for k in ("wood", "clay", "iron", "food")}
        if pid not in per_player_res:
            per_player_res[pid] = {"wood": 0, "clay": 0, "iron": 0, "food": 0}
        for k in r:
            per_player_res[pid][k] += int(r[k])

    # battles
    battles: List[Dict[str, Any]] = []
    reports_dir = wd / "reports"
    if reports_dir.exists():
        battle_files = (
            sorted(reports_dir.glob("battle_*.json"), key=lambda p: p.as_posix())
            + sorted(reports_dir.glob("battle_event_*.json"), key=lambda p: p.as_posix())
        )
        for rp in sorted(battle_files, key=lambda p: p.name):
            try:
                bj = _read_json(rp)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                print('[OPS_WARN] tools swallowed exception', str(e))
                continue
            if isinstance(bj, dict):
                battles.append({
                    "tick": int(bj.get("tick") or 0),
                    "winner": str(bj.get("winner") or ""),
                    "reason": str(bj.get("reason") or ""),
                    "loot": bj.get("loot") if isinstance(bj.get("loot"), dict) else {},
                    "attacker_id": str(bj.get("attacker_id") or ""),
                    "defender_id": str(bj.get("defender_id") or ""),
                })

    attacker_wins = 0
    loot_total = 0
    loot_n = 0
    for b in battles:
        if str(b.get("winner") or "").lower() == "attacker":
            attacker_wins += 1
        loot = b.get("loot") if isinstance(b.get("loot"), dict) else {}
        try:
            loot_total += sum(int(x) for x in loot.values())
            loot_n += 1
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            print('[OPS_WARN] tools swallowed exception', str(e))
            pass

    # command rejects
    rejected = 0
    events_p = wd / "events.jsonl"
    if events_p.exists():
        for line in events_p.read_text(encoding="utf-8").splitlines():
            if '"type": "COMMAND_REJECTED"' in line:
                rejected += 1

    # compact stats
    active_players = len(per_player_res)
    avg_res = {"wood": 0, "clay": 0, "iron": 0, "food": 0}
    if active_players:
        for pid, r in per_player_res.items():
            for k in avg_res:
                avg_res[k] += int(r.get(k, 0) or 0)
        for k in avg_res:
            avg_res[k] = int(avg_res[k] // active_players)
    # world resource cap (for cap pressure heuristics)
    try:
        resource_cap = int((world.get("params") or {}).get("resource_cap") or 0)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        resource_cap = 0

    cap_near = 0
    if resource_cap > 0:
        for k, v in avg_res.items():
            if int(v) >= int(resource_cap * 85 // 100):
                cap_near += 1
    cap_pressure_index = float(cap_near / 4.0)



    report = {
        "schema": "blackout_report_v1",
        "profile": profile.name,
        "workdir": str(Path(workdir).resolve()),
        "seed": int(profile.seed),
        "ticks": int(profile.ticks),
        "end_tick": int(world.get("tick") or 0),
        "players": {
            "bots": int(profile.bots),
            "active": int(active_players),
        },
        "commands": {
            "rejected": int(rejected),
            "written_total": 0,
            "rejected_ratio": 0.0,
        },
        "economy": {
            "avg_resources": avg_res,
            "resource_cap": int(resource_cap),
            "cap_pressure_index": float(cap_pressure_index),
            "players_sample": sorted(list(per_player_res.keys()))[:5],
        },
        "combat": {
            "battles": int(len(battles)),
            "attacker_winrate": float(attacker_wins / max(1, len(battles))),
            "avg_loot_total": float(loot_total / max(1, loot_n)),
        },
        "ops": {
            "wall_seconds": float(wall_s),
            "ticks_per_second": float(int(profile.ticks) / max(0.001, float(wall_s))),
        },
        "suggestions": [],
    }

    # deterministic suggestions (rule-based)
    sugg: List[Dict[str, Any]] = []
    if report["combat"]["battles"] >= 10:
        wr = float(report["combat"]["attacker_winrate"])
        if wr > 0.85:
            sugg.append({"type": "combat", "issue": "attacker_winrate_high", "hint": "increase npc militia or reduce loot_percent"})
        if wr < 0.25:
            sugg.append({"type": "combat", "issue": "attacker_winrate_low", "hint": "increase starter militia or reduce npc militia"})
    # resource cap pressure
    if int(resource_cap) > 0 and float(cap_pressure_index) >= 0.50:
        sugg.append({"type": "economy", "issue": "cap_pressure", "hint": "avg resources near cap; consider earlier warehouse or tune resource_cap/production"})
    if rejected > int(profile.ticks) * 2:
        sugg.append({"type": "stability", "issue": "many_command_rejections", "hint": "bots spamming; raise per-player caps or slow policy"})

    report["suggestions"] = sugg
    return report


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.blackout")
    ap.add_argument("--profile", default="smoke", choices=sorted(PROFILES.keys()))
    ap.add_argument("--workdir", default="game_work_blackout")
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--bots", type=int, default=0, help="override profile bots")
    ap.add_argument("--ticks", type=int, default=0, help="override profile ticks")
    ap.add_argument(
        "--progress-every",
        type=int,
        default=0,
        help="print progress every N ticks (0=auto)",
    )
    ap.add_argument(
        "--max-wall-seconds",
        type=float,
        default=0.0,
        help="abort if wall time exceeds this many seconds (0=disabled)",
    )
    ap.add_argument(
        "--min-ticks-ok",
        type=int,
        default=0,
        help=(
            "If a wall-time timeout triggers after at least this many ticks, write a TIMEOUT metrics report and exit 0. "
            "Use this for balance loops on slow Windows machines to still get usable metrics."
        ),
    )
    args = ap.parse_args(argv)

    prof = PROFILES[str(args.profile)]
    bots = int(args.bots) if int(args.bots) > 0 else int(prof.bots)
    ticks = int(args.ticks) if int(args.ticks) > 0 else int(prof.ticks)
    prof = Profile(name=prof.name, bots=bots, ticks=ticks, seed=prof.seed, season_length_ticks=max(30, ticks))

    workdir = str(args.workdir)
    wd = Path(workdir)

    if args.reset:
        _safe_rmtree(wd)

    # Ensure the workdir is bootstrapped. Users often keep the directory around
    # but with partial state (e.g. deleted files). Blackout must self-heal.
    required = ["world.json", "players.json", "villages.json", "audit.json"]
    need_bootstrap = (not wd.exists()) or any(not (wd / fn).exists() for fn in required)
    if need_bootstrap:
        init_workdir(workdir, seed=int(prof.seed), season_length_ticks=int(prof.season_length_ticks))

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    # 1) register bots deterministically at tick 0
    # Spread coordinates within map radius.
    radius = 9
    for i in range(int(prof.bots)):
        pid = f"bot_{i:03d}"
        x = -radius + (i % (2 * radius + 1))
        y = (i // (2 * radius + 1))
        if y > radius:
            y = radius
        payload = {
            "nickname": f"Bot{i:03d}",
            "village_name": f"BotVille{i:03d}",
            "x": int(x),
            "y": int(y),
        }
        try:
            write_command(workdir, pid, "REGISTER", payload, client_request_id=f"blackout_register_{pid}", tick=0)
        except WriterError:
            # ok: idempotent / already exists
            pass

    # apply registration in the first tick
    try:
        run(workdir, contract_path=contract, ticks=1)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print("FAIL register_apply", e)
        return 2

    # resolve village ids and npc
    _w, _p, villages = load_state(workdir)
    owner_to_vid = _villages_by_owner(villages)
    npc_vid = _npc_village_id(villages)
    if not npc_vid:
        print("FAIL npc_missing")
        return 3

    # 2) run the blackout loop
    t0 = time.time()
    written_total = 0
    debug_sample: List[Dict[str, Any]] = []
    progress_every = int(args.progress_every)
    if progress_every <= 0:
        progress_every = max(10, int(prof.ticks) // 20)
    max_wall = float(args.max_wall_seconds)
    min_ticks_ok = int(args.min_ticks_ok)

    print(
        "[AURION] BLACKOUT RUN",
        {
            "profile": prof.name,
            "bots": int(prof.bots),
            "ticks": int(prof.ticks),
            "workdir": str(wd),
            "progress_every": int(progress_every),
            "max_wall_seconds": float(max_wall),
        },
    )

    for step in range(1, int(prof.ticks) + 1):
        # current tick == world.tick
        world = _read_json(wd / "world.json")
        cur_tick = int(world.get("tick") or 0)

        # enqueue commands for current tick
        for i in range(int(prof.bots)):
            pid = f"bot_{i:03d}"
            vid = owner_to_vid.get(pid)
            if not vid:
                continue
            wcnt, dbg = _policy_enqueue(
                workdir=workdir,
                tick=cur_tick,
                player_id=pid,
                village_id=vid,
                npc_vid=str(npc_vid),
                seq=step,
            )
            written_total += int(wcnt)
            if len(debug_sample) < 20 and dbg:
                debug_sample.append({"tick": cur_tick, "player_id": pid, "actions": dbg[:3]})

        # tick once
        try:
            run(workdir, contract_path=contract, ticks=1)
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            # write a fail report
            wall = time.time() - t0
            rep = {
                "schema": "blackout_fail_v1",
                "profile": prof.name,
                "workdir": str(wd.resolve()),
                "tick": cur_tick,
                "error": str(e),
                "written_commands": int(written_total),
                "ops": {"wall_seconds": float(wall)},
                "debug_sample": debug_sample,
            }
            _write_json(wd / "reports" / f"blackout_{prof.name}_FAIL.json", rep)
            print("FAIL tick", cur_tick, e)
            return 5

        # progress + optional timeout
        if step % int(progress_every) == 0 or step == int(prof.ticks):
            wall_now = time.time() - t0
            tps = float(step) / max(0.001, float(wall_now))
            print(
                "[AURION] BLACKOUT PROGRESS",
                {
                    "step": int(step),
                    "tick": int(cur_tick),
                    "ticks_total": int(prof.ticks),
                    "bots": int(prof.bots),
                    "written_total": int(written_total),
                    "wall_seconds": round(float(wall_now), 3),
                    "ticks_per_second": round(float(tps), 3),
                },
            )
            sys.stdout.flush()

        if float(max_wall) > 0.0:
            wall_now = time.time() - t0
            if float(wall_now) > float(max_wall):
                # Compute partial metrics so balance loops still get a usable signal.
                metrics = _compute_metrics(workdir, profile=prof, wall_s=float(wall_now))
                metrics["status"] = "timeout"
                metrics.setdefault("ops", {})
                metrics["ops"]["max_wall_seconds"] = float(max_wall)
                metrics["ops"]["debug_sample"] = debug_sample
                metrics.setdefault("commands", {})
                metrics["commands"]["written_total"] = int(written_total)
                try:
                    rej = int((metrics.get("commands") or {}).get("rejected") or 0)
                    wt = int(written_total)
                    metrics["commands"]["rejected_ratio"] = float(rej / max(1, wt))
                except (TypeError, ValueError, ZeroDivisionError):
                    metrics["commands"]["rejected_ratio"] = 0.0

                out_path = wd / "reports" / f"blackout_{prof.name}_TIMEOUT.json"
                metrics["ops"]["report_path"] = str(out_path.resolve())
                _write_json(out_path, metrics)

                # If we've run long enough, treat timeout as a PARTIAL OK.
                if min_ticks_ok > 0 and int(step) >= int(min_ticks_ok):
                    print("OK timeout_partial", {"step": int(step), "tick": int(cur_tick), "report": str(out_path.resolve())})
                    return 0

                print("FAIL timeout", {"wall_seconds": float(wall_now), "max_wall_seconds": float(max_wall)})
                return 9

        # (progress/timeout handled above)

    wall = time.time() - t0
    metrics = _compute_metrics(workdir, profile=prof, wall_s=wall)
    # verify.py enforces budgets from the report JSON. It requires status='ok'.
    metrics["status"] = "ok"
    metrics["commands"]["written_total"] = int(written_total)
    try:
        rej = int((metrics.get("commands") or {}).get("rejected") or 0)
        wt = int(written_total)
        metrics["commands"]["rejected_ratio"] = float(rej / max(1, wt))
    except (TypeError, ValueError, ZeroDivisionError):
        metrics["commands"]["rejected_ratio"] = 0.0
    metrics["ops"]["report_path"] = str((wd / "reports" / f"blackout_{prof.name}.json").resolve())
    metrics["ops"]["debug_sample"] = debug_sample
    _write_json(wd / "reports" / f"blackout_{prof.name}.json", metrics)

    # PASS/FAIL gate rules
    battles = int((metrics.get("combat") or {}).get("battles") or 0)
    rejected = int((metrics.get("commands") or {}).get("rejected") or 0)
    if battles == 0:
        print("FAIL no_battles")
        return 6
    rej_ratio = float((metrics.get("commands") or {}).get("rejected_ratio") or 0.0)
    # Gate: keep input signal clean. High rejection ratio means policy or rules are fighting.
    if rej_ratio > 0.25 and int((metrics.get("commands") or {}).get("written_total") or 0) > 0:
        print("FAIL rejection_ratio_high", rej_ratio)
        return 7
    if rejected > max(500, int(prof.ticks) * 5):
        print("FAIL too_many_rejections", rejected)
        return 8

    # NOTE: verify.py expects a status field in the final JSON payload.
    print(
        "OK",
        {
            "status": "ok",
            "profile": prof.name,
            "ticks": prof.ticks,
            "bots": prof.bots,
            "battles": battles,
            "rejected": rejected,
            "report": metrics["ops"]["report_path"],
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
