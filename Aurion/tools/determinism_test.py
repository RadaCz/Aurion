"""Determinism gate for Aurion (offline, file-based).

Runs blackout smoke twice with identical seed and compares:
- truth files: world.json, players.json, villages.json, audit.json
- blackout report: blackout_smoke.json (excluding ops wall-time fields)

Exit codes:
 0 = PASS
 2 = FAIL (mismatch)
 3 = FAIL (execution)

Notes
-----
- This gate ignores wall-clock timing and derived ticks_per_second.
- It asserts byte-stable canonical JSON writes across runs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict


REQUIRED_TRUTH = ["world.json", "players.json", "villages.json", "audit.json"]


def _sha256_bytes(b: bytes) -> str:
    h = hashlib.sha256()
    h.update(b)
    return h.hexdigest()


def _read_bytes(p: Path) -> bytes:
    return p.read_bytes()


def _read_json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def _norm_report(obj: Dict[str, Any]) -> Dict[str, Any]:
    o = json.loads(json.dumps(obj, sort_keys=True, ensure_ascii=False))
    ops = o.get("ops")
    if isinstance(ops, dict):
        ops.pop("wall_seconds", None)
        ops.pop("ticks_per_second", None)
        ops.pop("report_path", None)
        o.pop("workdir", None)
    return o


def _run_blackout(*, repo_root: Path, workdir: Path, profile: str, ticks: int, bots: int) -> int:
    cmd = [sys.executable, str(repo_root / "tools" / "blackout_test.py"), "--profile", str(profile), "--reset", "--workdir", str(workdir)]
    if int(ticks) > 0:
        cmd += ["--ticks", str(int(ticks))]
    if int(bots) > 0:
        cmd += ["--bots", str(int(bots))]
    p = subprocess.run(cmd, cwd=str(repo_root), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    sys.stdout.write(p.stdout)
    return int(p.returncode)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.determinism_test")
    ap.add_argument("--profile", default="smoke")
    ap.add_argument("--ticks", type=int, default=0, help="override ticks (0 uses profile)")
    ap.add_argument("--bots", type=int, default=0, help="override bots (0 uses profile)")
    ap.add_argument("--keep", action="store_true", help="keep workdirs for inspection")
    args = ap.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]
    wd1 = repo_root / "game_work_det_run1"
    wd2 = repo_root / "game_work_det_run2"

    if wd1.exists():
        shutil.rmtree(wd1)
    if wd2.exists():
        shutil.rmtree(wd2)

    rc1 = _run_blackout(repo_root=repo_root, workdir=wd1, profile=str(args.profile), ticks=int(args.ticks), bots=int(args.bots))
    if rc1 != 0:
        return 3
    rc2 = _run_blackout(repo_root=repo_root, workdir=wd2, profile=str(args.profile), ticks=int(args.ticks), bots=int(args.bots))
    if rc2 != 0:
        return 3

    # Compare truth bytes
    for fn in REQUIRED_TRUTH:
        p1 = wd1 / fn
        p2 = wd2 / fn
        if not p1.exists() or not p2.exists():
            print(f"FAIL missing_truth_file {fn}")
            return 2
        h1 = _sha256_bytes(_read_bytes(p1))
        h2 = _sha256_bytes(_read_bytes(p2))
        if h1 != h2:
            print(f"FAIL truth_mismatch {fn} {h1} {h2}")
            return 2

    # Compare normalized report
    r1p = wd1 / "reports" / "blackout_smoke.json"
    r2p = wd2 / "reports" / "blackout_smoke.json"
    if not r1p.exists() or not r2p.exists():
        print("FAIL missing_report")
        return 2

    r1 = _norm_report(_read_json(r1p))
    r2 = _norm_report(_read_json(r2p))
    if r1 != r2:
        print("FAIL report_mismatch")
        return 2

    print("OK", {"profile": str(args.profile), "ticks": int(args.ticks), "bots": int(args.bots)})

    if not args.keep:
        shutil.rmtree(wd1, ignore_errors=True)
        shutil.rmtree(wd2, ignore_errors=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
