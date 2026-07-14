"""End-to-end 'happy path' runner for the MVP game.

Goal: prove a human-playable loop without manual JSON edits:

  start -> ensure village -> BUILD farm -> TRAIN militia -> ATTACK -> fetch report+replay

This is intentionally *not* a new gameplay system.
It is a convenience runner over the existing command contract + tick runner.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Dict, Any, Tuple, List


# Ensure repo root on sys.path (Windows-friendly when run as a script)
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from game.mvp.tick_runner import init_workdir, run
from game.client_writer import write_command, ensure_player_and_village


def _read_json(p: Path) -> Dict[str, Any]:
    import json

    return json.loads(p.read_text(encoding="utf-8"))


def _village_ids_for_player(workdir: str, player_id: str) -> List[str]:
    v = _read_json(Path(workdir) / "villages.json")
    vmap = v.get("villages") or {}
    owned = [vid for vid, obj in vmap.items() if isinstance(obj, dict) and obj.get("owner_id") == player_id]
    return sorted([str(x) for x in owned])


def _list_reports(workdir: str) -> List[Path]:
    rep = Path(workdir) / "reports"
    if not rep.exists():
        return []
    items = sorted([p for p in rep.glob("*.json") if p.is_file()], key=lambda p: p.name)
    return items


def _latest_battle_report(workdir: str) -> Tuple[Path | None, Dict[str, Any] | None]:
    reps = [p for p in _list_reports(workdir) if p.name.startswith("battle_")]
    if not reps:
        return None, None
    p = reps[-1]
    return p, _read_json(p)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.game_happy_path")
    ap.add_argument("workdir", help="game workdir root")
    ap.add_argument("--clean", action="store_true", help="delete workdir before running")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--ticks-between", type=int, default=1, help="ticks after village ensure")
    ap.add_argument("--player-a", default="web_alice")
    ap.add_argument("--player-b", default="web_bob")
    args = ap.parse_args(argv)

    wd = Path(args.workdir)
    if args.clean and wd.exists():
        all_paths = sorted(wd.glob("**/*"), key=lambda p: p.as_posix())
        for child in all_paths:
            if child.is_file():
                child.unlink()
        # remove empty dirs (bottom-up)
        for d in sorted([p for p in all_paths if p.is_dir()], key=lambda p: len(str(p)), reverse=True):
            try:
                d.rmdir()
            except OSError:
                pass

    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=int(args.seed))

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    # 1) Ensure both players exist + queue FOUND_VILLAGE (idempotent)
    ensure_player_and_village(str(wd), args.player_a, player_name="Alice", village_name="AliceVille", client_request_id="hp_a_ensure")
    ensure_player_and_village(str(wd), args.player_b, player_name="Bob", village_name="BobVille", client_request_id="hp_b_ensure")
    run(str(wd), contract_path=contract, ticks=int(args.ticks_between))

    a_vids = _village_ids_for_player(str(wd), args.player_a)
    b_vids = _village_ids_for_player(str(wd), args.player_b)
    if not a_vids or not b_vids:
        raise SystemExit("happy_path_failed: missing villages after ensure")
    a_v = a_vids[0]
    b_v = b_vids[0]

    # 2) BUILD farm lvl1 — 2026-07-13 Round 3 friction rebase raised
    # build_duration_ticks(1) from 4 → 5, so poll to completion instead of a
    # fixed 5-tick wait (edge-case at exactly the completion boundary).
    write_command(str(wd), args.player_a, "BUILD", {"village_id": a_v, "building": "farm"}, client_request_id="hp_a_build_farm")
    for _ in range(10):
        run(str(wd), contract_path=contract, ticks=1)
        v_now = _read_json(wd / "villages.json").get("villages", {}).get(a_v) or {}
        if int((v_now.get("buildings") or {}).get("farm") or 0) >= 1:
            break

    # 3) TRAIN militia 5 — 2026-07-13 Round 3 friction rebase: militia now
    # costs 2/2/1/1 per unit (was 0/0/0/0). Top up resources so tool works
    # regardless of production levels at whatever tick we're at. See
    # DECISIONS.md 'Unit-cost friction rebase'.
    import json as _json
    _vdoc = _read_json(wd / "villages.json")
    _v = (_vdoc.get("villages") or {}).get(a_v) or {}
    _res = _v.get("resources") or {}
    _res["wood"] = max(int(_res.get("wood") or 0), 100)
    _res["clay"] = max(int(_res.get("clay") or 0), 100)
    _res["iron"] = max(int(_res.get("iron") or 0), 50)
    _res["food"] = max(int(_res.get("food") or 0), 50)
    _v["resources"] = _res
    _vdoc["villages"][a_v] = _v
    (wd / "villages.json").write_text(
        _json.dumps(_vdoc, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    write_command(str(wd), args.player_a, "TRAIN", {"village_id": a_v, "unit": "militia", "count": 5}, client_request_id="hp_a_train_5")
    run(str(wd), contract_path=contract, ticks=3)

    # 4) ATTACK (travel ~3 ticks)
    write_command(
        str(wd),
        args.player_a,
        "ATTACK",
        {"from_village_id": a_v, "to_village_id": b_v, "troops": {"militia": 5}},
        client_request_id="hp_a_attack_1",
    )
    run(str(wd), contract_path=contract, ticks=6)

    # 5) Fetch latest battle report + referenced replay (if any)
    rep_path, rep = _latest_battle_report(str(wd))
    if rep_path is None or rep is None:
        raise SystemExit("happy_path_failed: no battle report generated")

    replay_ref = rep.get("replay_ref") or (rep.get("report") or {}).get("replay_ref") or {}
    replay_path = replay_ref.get("path")
    if replay_path:
        rp = (wd / replay_path).resolve() if not str(replay_path).startswith(str(wd)) else Path(replay_path)
        if not rp.exists():
            # fallback: common naming
            rp = wd / "replays" / (rep_path.name)
    else:
        rp = wd / "replays" / rep_path.name

    out = {
        "status": "ok",
        "seed": int(args.seed),
        "players": {"A": args.player_a, "B": args.player_b},
        "villages": {"A": a_v, "B": b_v},
        "battle_report": str(rep_path.relative_to(wd) if rep_path.is_absolute() and rep_path.exists() else rep_path),
        "replay": str(rp.relative_to(wd) if rp.exists() else rp),
    }
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
