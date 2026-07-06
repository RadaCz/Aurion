from __future__ import annotations

import argparse
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps
from game.mvp.tick_runner import init_workdir, run_tick
from tools.economy_invariants import check_workdir


def run_sim(workdir: str, *, ticks: int, seed: int) -> dict:
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=int(seed), season_length_ticks=1000)
    for _ in range(int(ticks)):
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
    inv = check_workdir(str(wd))
    out = {
        "ok": bool(inv.get("ok")),
        "problems": inv.get("problems"),
        "ticks": int(ticks),
        "seed": int(seed),
    }
    # Persist a deterministic report for nightly gates and postmortems.
    rep = wd / "reports" / "long_run_sim.json"
    rep.parent.mkdir(parents=True, exist_ok=True)
    rep.write_text(canonical_dumps(out) + "\n", encoding="utf-8", newline="\n")
    out["report_path"] = str(rep.resolve())
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--ticks", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    res = run_sim(args.workdir, ticks=args.ticks, seed=args.seed)
    print(res)
    return 0 if res.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
