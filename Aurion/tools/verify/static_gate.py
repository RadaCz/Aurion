"""Aurion static gate.

Goals:
  - deterministic output
  - no silent skips
  - no third-party Python deps required for the script itself

Checks (in order):
  1) python -m compileall (ENFORCED)
  2) optional: ruff (if available on PATH)
  3) optional: mypy (if available on PATH)

Exit codes:
  0 = pass
  1 = failed checks
  2 = invalid args

Note:
  Missing optional tools are reported explicitly.
  By default, optional tool *failures* are reported but DO NOT fail the gate.
  With --enforce-optional, optional tool failures DO fail the gate.
  With --require-optional, missing optional tools fail the gate.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from aurion_core.path_policy import assert_repo_write_allowed


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: str  # PASS | FAIL | MISSING
    returncode: Optional[int]
    command: List[str]


def _run_cmd(cmd: List[str], cwd: Path) -> int:
    completed = subprocess.run(cmd, cwd=str(cwd), check=False)
    return int(completed.returncode)


def _run_cmd_capture(cmd: List[str], cwd: Path) -> Tuple[int, str, str]:
    completed = subprocess.run(
        cmd,
        cwd=str(cwd),
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return int(completed.returncode), str(completed.stdout or ""), str(completed.stderr or "")


def _which(tool: str) -> Optional[str]:
    return shutil.which(tool)


def _write_summary(artifacts_dir: Path, results: List[CheckResult]) -> None:
    assert_repo_write_allowed(artifacts_dir)
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "aurion.static_gate.v1",
        "cwd": str(Path.cwd()),
        "results": [
            {
                "name": r.name,
                "status": r.status,
                "returncode": r.returncode,
                "command": r.command,
            }
            for r in results
        ],
    }
    (artifacts_dir / "summary.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False), encoding="utf-8"
    )


def _write_tool_output(artifacts_dir: Path, tool: str, out: str, err: str) -> None:
    assert_repo_write_allowed(artifacts_dir)
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    (artifacts_dir / f"{tool}.stdout.txt").write_text(out, encoding="utf-8")
    (artifacts_dir / f"{tool}.stderr.txt").write_text(err, encoding="utf-8")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--artifacts-dir",
        default=".artifacts/static",
        help="Where to write summary.json (default: .artifacts/static)",
    )
    parser.add_argument(
        "--require-optional",
        action="store_true",
        help="Fail if optional tools (ruff/mypy) are missing",
    )
    parser.add_argument(
        "--enforce-optional",
        action="store_true",
        help="Fail if optional tools (ruff/mypy) report failures",
    )
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[2]
    artifacts_dir = repo_root / str(args.artifacts_dir)

    results: List[CheckResult] = []
    failures: int = 0

    # 1) compileall
    compile_cmd = [
        os.fspath(Path(sys_exe())),
        "-m",
        "compileall",
        "-q",
        os.fspath(repo_root),
    ]
    rc = _run_cmd(compile_cmd, cwd=repo_root)
    if rc == 0:
        results.append(CheckResult("compileall", "PASS", rc, compile_cmd))
    else:
        results.append(CheckResult("compileall", "FAIL", rc, compile_cmd))
        failures += 1

    # 2) ruff (optional)
    ruff_path = _which("ruff")
    ruff_cmd = ["ruff", "check", "."]
    if ruff_path is None:
        results.append(CheckResult("ruff", "MISSING", None, ruff_cmd))
        if args.require_optional:
            failures += 1
    else:
        rc, out, err = _run_cmd_capture(ruff_cmd, cwd=repo_root)
        _write_tool_output(artifacts_dir, "ruff", out, err)
        if rc == 0:
            results.append(CheckResult("ruff", "PASS", rc, ruff_cmd))
            print("[AURION] static: ruff=PASS")
        else:
            results.append(CheckResult("ruff", "FAIL", rc, ruff_cmd))
            print("[AURION] static: ruff=FAIL (see artifacts)")
            if args.enforce_optional:
                failures += 1

    # 3) mypy (optional)
    mypy_path = _which("mypy")
    mypy_cmd = ["mypy", "."]
    if mypy_path is None:
        results.append(CheckResult("mypy", "MISSING", None, mypy_cmd))
        if args.require_optional:
            failures += 1
    else:
        rc, out, err = _run_cmd_capture(mypy_cmd, cwd=repo_root)
        _write_tool_output(artifacts_dir, "mypy", out, err)
        if rc == 0:
            results.append(CheckResult("mypy", "PASS", rc, mypy_cmd))
            print("[AURION] static: mypy=PASS")
        else:
            results.append(CheckResult("mypy", "FAIL", rc, mypy_cmd))
            print("[AURION] static: mypy=FAIL (see artifacts)")
            if args.enforce_optional:
                failures += 1

    _write_summary(artifacts_dir, results)
    return 0 if failures == 0 else 1


def sys_exe() -> str:
    # Isolated helper to avoid importing sys at module import time in some weird runners.
    import sys

    return sys.executable


if __name__ == "__main__":
    raise SystemExit(main())
