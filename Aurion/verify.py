from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import List, Optional, Tuple

import json


def _repo_root() -> Path:
    return Path(__file__).resolve().parent


def _run(cmd: List[str]) -> int:
    # Deterministic, no shell.
    try:
        subprocess.check_call(cmd)
        return 0
    except subprocess.CalledProcessError as e:
        return int(e.returncode or 1)


def _run_compileall(root: Path) -> int:
    return _run([sys.executable, "-m", "compileall", "-q", str(root)])


def _run_repo_safety_checks(root: Path) -> int:
    rc = _run([sys.executable, "-m", "tools.verify.import_boundary_check", "--root", str(root)])
    if rc != 0:
        return rc
    return _run([sys.executable, "-m", "tools.verify.no_todos_check", "--root", str(root)])


def _run_pytest(root: Path, nodeids: Optional[List[str]] = None) -> int:
    base = [sys.executable, "-m", "pytest"]
    if nodeids:
        return _run(base + nodeids)
    return _run(base)


def _run_pytest_shards(root: Path, shard_size: int, shard_from: Optional[int], shard_to: Optional[int]) -> int:
    cmd: List[str] = [
        sys.executable,
        "-m",
        "tools.verify.pytest_shards",
        "--shard-size",
        str(shard_size),
    ]
    if shard_from is not None:
        cmd += ["--shard-from", str(shard_from)]
    if shard_to is not None:
        cmd += ["--shard-to", str(shard_to)]
    return _run(cmd)






def _run_tool_module(module: str, args: List[str]) -> int:
    return _run([sys.executable, "-m", module] + args)


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _budget_fail(msg: str) -> int:
    print(f"[AURION][BUDGET_FAIL] {msg}", file=sys.stderr)
    return 2


def _enforce_blackout_budget(report_path: Path, *, min_tps: float, max_reject_ratio: float) -> int:
    if not report_path.exists():
        return _budget_fail(f"missing report: {report_path}")
    m = _read_json(report_path)
    status = str(m.get("status") or "")
    if status != "ok":
        return _budget_fail(f"blackout status={status!r} report={report_path}")
    ops = m.get("ops") if isinstance(m.get("ops"), dict) else {}
    tps = float(ops.get("ticks_per_second") or 0.0)
    if tps < float(min_tps):
        return _budget_fail(f"ticks_per_second {tps:.3f} < {float(min_tps):.3f} report={report_path}")
    cmds = m.get("commands") if isinstance(m.get("commands"), dict) else {}
    rr = float(cmds.get("rejected_ratio") or 0.0)
    if rr > float(max_reject_ratio):
        return _budget_fail(f"rejected_ratio {rr:.3f} > {float(max_reject_ratio):.3f} report={report_path}")
    return 0


def _enforce_longrun_budget(report_path: Path) -> int:
    if not report_path.exists():
        return _budget_fail(f"missing report: {report_path}")
    m = _read_json(report_path)
    if not bool(m.get("ok")):
        problems = m.get("problems")
        return _budget_fail(f"long_run_sim ok=false problems={problems!r} report={report_path}")
    return 0

def _parse_int(name: str, s: str) -> int:
    try:
        v = int(s)
    except ValueError as e:
        raise SystemExit(f"Invalid {name}={s!r} (expected int)") from e
    return v


def _split_args(argv: List[str]) -> Tuple[List[str], List[str]]:
    # Returns (positional, rest)
    pos: List[str] = []
    rest: List[str] = []
    saw_rest = False
    for a in argv:
        if a == "--":
            saw_rest = True
            continue
        if saw_rest:
            rest.append(a)
        else:
            pos.append(a)
    return pos, rest


def main(argv: Optional[List[str]] = None) -> int:
    if argv is None:
        argv = sys.argv[1:]

    root = _repo_root()
    os.chdir(str(root))

    if not argv or argv[0] in {"-h", "--help", "help"}:
        print(
            "Usage:\n"
            "  python verify.py static\n"
            "  python verify.py tests [--shard-size N] [--shard-from A] [--shard-to B]\n"
            "  python verify.py pr\n"
            "  python verify.py nightly\n"
            "\n"
            "Notes:\n"
            "  - Do NOT run .cmd via python. Use: .\\VERIFY.cmd <mode>\n"
        )
        return 0

    mode = argv[0].strip().lower()
    args = argv[1:]

    if mode == "static":
        return _run_compileall(root)

    if mode == "tests":
        shard_size: Optional[int] = None
        shard_from: Optional[int] = None
        shard_to: Optional[int] = None

        # Minimal flag parsing, deterministic.
        i = 0
        while i < len(args):
            a = args[i]
            if a == "--shard-size":
                if i + 1 >= len(args):
                    raise SystemExit("--shard-size requires value")
                shard_size = _parse_int("shard_size", args[i + 1])
                i += 2
                continue
            if a == "--shard-from":
                if i + 1 >= len(args):
                    raise SystemExit("--shard-from requires value")
                shard_from = _parse_int("shard_from", args[i + 1])
                i += 2
                continue
            if a == "--shard-to":
                if i + 1 >= len(args):
                    raise SystemExit("--shard-to requires value")
                shard_to = _parse_int("shard_to", args[i + 1])
                i += 2
                continue
            # Unknown arg => treat as passthrough nodeid? Keep simple: stop parsing.
            break

        if shard_size is not None:
            if shard_size <= 0:
                raise SystemExit("--shard-size must be > 0")
            if shard_from is not None and shard_from <= 0:
                raise SystemExit("--shard-from must be > 0")
            if shard_to is not None and shard_to <= 0:
                raise SystemExit("--shard-to must be > 0")
            if shard_from is not None and shard_to is not None and shard_to < shard_from:
                raise SystemExit("--shard-to must be >= --shard-from")
            return _run_pytest_shards(root, shard_size, shard_from, shard_to)

        # No shard flags => run full suite.
        return _run_pytest(root)

    if mode == "pr":
        rc = _run_compileall(root)
        if rc != 0:
            return rc
        rc = _run_repo_safety_checks(root)
        if rc != 0:
            return rc
        return _run_pytest(root)

    if mode == "nightly":
        rc = _run_compileall(root)
        if rc != 0:
            return rc
        rc = _run_repo_safety_checks(root)
        if rc != 0:
            return rc
        rc = _run_tool_module("tools.verify.beta_health_gate", [])
        if rc != 0:
            return rc
        rc = _run_tool_module("tools.verify.play_single_origin_gate", [])
        if rc != 0:
            return rc
        rc = _run_tool_module("tools.verify.beta_auto60s_gate", [])
        if rc != 0:
            return rc
        rc = _run_pytest(root)
        if rc != 0:
            return rc

        # Nightly tool gates (deterministic arguments; no auto-scaling).
        # Keep workdirs stable so artifacts can be inspected after failure.
        # --- Performance/soak budgets (hard fail) ---
        # NOTE: budgets are conservative to avoid false fails on slower Windows machines.
        # These are OPS-only budgets; they do not affect truth determinism.
        rc = _run_tool_module(
            "tools.blackout_test",
            ["--profile", "smoke", "--workdir", "game_work_blackout", "--reset", "--max-wall-seconds", "180"],
        )
        if rc != 0:
            return rc
        rc = _enforce_blackout_budget(
            root / "game_work_blackout" / "reports" / "blackout_smoke.json",
            min_tps=2.0,
            max_reject_ratio=0.70,
        )
        if rc != 0:
            return rc

        rc = _run_tool_module(
            "tools.balance_loop",
            ["--profile", "smoke", "--workdir", "game_work_balance", "--reset", "--max-wall-seconds", "180"],
        )
        if rc != 0:
            return rc
        # balance_loop is a wrapper around blackout_test; enforce the produced report.
        rc = _enforce_blackout_budget(
            root / "game_work_balance" / "reports" / "blackout_smoke.json",
            min_tps=1.0,
            max_reject_ratio=0.80,
        )
        if rc != 0:
            return rc

        rc = _run_tool_module("tools.long_run_sim", ["--workdir", "game_work_longrun", "--ticks", "800", "--seed", "0"])
        if rc != 0:
            return rc
        rc = _enforce_longrun_budget(root / "game_work_longrun" / "reports" / "long_run_sim.json")
        if rc != 0:
            return rc

        # --- Phase 2.1: NPC-only loop + metriky (must succeed without players) ---
        # Deterministic seed is fixed by the tool (seed=1).
        rc = _run_tool_module(
            "tools.phase2_1_npc_only_loop",
            ["--workdir", "game_work_npc_only", "--ticks", "120", "--seed", "1"],
        )
        if rc != 0:
            return rc

        # --- Phase 2.1 metrics gate (conservative thresholds; fail-closed) ---
        rc = _run_tool_module(
            "tools.phase2_1_metrics_gate",
            ["--workdir", "game_work_npc_only", "--min-tps", "0.8", "--max-reject-ratio", "0.90", "--min-battles", "1"],
        )
        if rc != 0:
            return rc

        # --- Phase 2.2 replay proof (hash stability from identical starts) ---
        rc = _run_tool_module(
            "tools.phase2_2_replay_proof",
            ["--workdir", "game_work_npc_only", "--ticks", "3", "--seed", "1"],
        )
        if rc != 0:
            return rc

        # --- Phase 9: invariant gate (fail-closed) ---
        # Runs after simulation steps so it evaluates real artifacts.
        rc = _run_tool_module(
            "tools.phase9_invariant_gate",
            [
                "--workdir",
                "game_work_blackout",
                "--workdir",
                "game_work_balance",
                "--workdir",
                "game_work_longrun",
                "--workdir",
                "game_work_npc_only",
            ],
        )
        if rc != 0:
            return rc

        # Chaos / fault-injection suite (deterministic)
        rc = _run_tool_module("tools.chaos_suite", ["--workdir", "game_work_chaos", "--seed", "0"])
        if rc != 0:
            return rc

        # UI smoke (deterministic, no browser)
        rc = _run_tool_module("tools.ui_runtime_smoke", [])
        if rc != 0:
            return rc

        # UI smoke (runtime, browser-driven via system Chrome/Chromium)
        # Browser-driven UI smoke:
        # - offline: always (fast, catches glue/runtime errors on core tab clicks)
        # - live: optional (starts play stack and runs a minimal seed->reports->replay flow)
        rc = _run_tool_module("tools.ui_browser_smoke", ["--mode", "offline", "--timeout-sec", "30"])
        if rc != 0:
            return rc

        if str(os.environ.get("AURION_UI_SMOKE_LIVE", "")).strip() == "1":
            rc = _run_tool_module(
                "tools.ui_browser_smoke",
                ["--mode", "live", "--timeout-sec", "45", "--tick-sec", "9999"],
            )
            if rc != 0:
                return rc

        return 0

    raise SystemExit(f"Unknown mode: {mode!r}. Use 'python verify.py --help'.")


if __name__ == "__main__":
    raise SystemExit(main())
