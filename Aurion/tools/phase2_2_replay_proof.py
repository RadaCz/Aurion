from __future__ import annotations

"""Phase 2.2 replay proof.

Runs determinism replay proof against a given workdir and writes a report into
workdir/reports/. This is OPS-only and must never mutate the source truth.

Exit codes:
  0 PASS
  2 FAIL (bad inputs / replay mismatch / execution failure)
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict


def run_replay_proof(*, repo_root: Path, workdir: Path, ticks: int, seed: int) -> Dict[str, Any]:
    src = workdir.resolve()
    if not src.exists():
        return {"ok": False, "reason": "missing_workdir", "workdir": str(src)}

    report_path = src / "reports" / "phase2_2_replay_proof.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable,
        "-m",
        "tools.determinism_replay",
        "--workdir",
        str(src),
        "--ticks",
        str(int(ticks)),
        "--seed",
        str(int(seed)),
        "--json_report",
        str(report_path),
    ]

    try:
        proc = subprocess.run(cmd, cwd=str(repo_root), capture_output=True, text=True)
    except (OSError, ValueError, TypeError) as e:
        return {"ok": False, "reason": "exec_error", "error": str(e), "cmd": cmd}

    ok = bool(proc.returncode == 0)
    out: Dict[str, Any] = {
        "ok": ok,
        "workdir": str(src),
        "ticks": int(ticks),
        "seed": int(seed),
        "rc": int(proc.returncode),
        "stdout": (proc.stdout or "").strip(),
        "stderr": (proc.stderr or "").strip(),
        "report_path": str(report_path),
    }
    # Deterministically serialize a wrapper report as well.
    (src / "reports" / "phase2_2_replay_proof_wrapper.json").write_text(
        json.dumps(out, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.phase2_2")
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--ticks", type=int, default=3)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]
    res = run_replay_proof(repo_root=repo_root, workdir=Path(str(args.workdir)), ticks=int(args.ticks), seed=int(args.seed))
    print(res)
    return 0 if bool(res.get("ok")) else 2


if __name__ == "__main__":
    raise SystemExit(main())
