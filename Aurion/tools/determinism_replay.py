"""Determinism replay proof.

Copies the current truth bundle from a source workdir into two clean sandboxes,
runs the deterministic tick runner for N ticks, and compares resulting truth
hashes.

Exit codes:
  0 OK
  2 bad inputs
  3 mismatch
  4 execution failure
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

# ensure repo root on sys.path (Windows-friendly when run as a script)
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from aurion_core.truth import TruthContract, truth_bundle, truth_hash
from game.mvp.tick_runner import run


def _copy_truth_bundle(src: Path, dst: Path, contract: TruthContract) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for rel, b in truth_bundle(src, contract):
        p = dst / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b)


def _replay_once(src_workdir: Path, ticks: int, seed: int) -> dict:
    contract = TruthContract.v1()
    game_contract = Path(ROOT) / "game" / "contracts" / "game_contract_v0.json"
    if not game_contract.exists():
        raise RuntimeError(f"missing game contract: {game_contract}")

    with tempfile.TemporaryDirectory(prefix="aurion_replay_") as td:
        wd = Path(td)
        _copy_truth_bundle(src_workdir, wd, contract)
        # Run deterministic ticks. No init: we start from copied truth.
        run(str(wd), contract_path=str(game_contract), ticks=int(ticks))
        h = truth_hash(wd, contract)
        return {"workdir": str(wd), "truth_hash": h}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True, help="source workdir to replay")
    ap.add_argument("--ticks", type=int, default=3)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--json_report", default="")
    args = ap.parse_args()

    src = Path(str(args.workdir)).resolve()
    if not src.exists():
        print(f"FAIL: missing workdir: {src}", file=sys.stderr)
        return 2

    report = {
        "schema": "determinism_replay_report_v1",
        "ok": False,
        "source_workdir": str(src),
        "ticks": int(args.ticks),
        "seed": int(args.seed),
        "A": {},
        "B": {},
    }

    try:
        A = _replay_once(src, ticks=int(args.ticks), seed=int(args.seed))
        B = _replay_once(src, ticks=int(args.ticks), seed=int(args.seed))
        report["A"] = A
        report["B"] = B
        if str(A.get("truth_hash")) != str(B.get("truth_hash")):
            report["ok"] = False
            _write_report(args.json_report, report)
            print("FAIL: mismatch", report["A"].get("truth_hash"), report["B"].get("truth_hash"), file=sys.stderr)
            return 3
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        report["ok"] = False
        report["error"] = str(e)
        _write_report(args.json_report, report)
        print(f"FAIL: {e}", file=sys.stderr)
        return 4

    report["ok"] = True
    _write_report(args.json_report, report)
    print("OK", report["A"].get("truth_hash"))
    return 0


def _write_report(path: str, report: dict) -> None:
    p = str(path or "").strip()
    if not p:
        return
    rp = Path(p)
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
