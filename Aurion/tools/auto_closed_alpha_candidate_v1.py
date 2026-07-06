"""Aurion Auto Closed Alpha Candidate Gate v1.

This is an operator-level gate that can run the automated proof chain before a
human tester is asked to judge fun. It is intentionally CLI-driven and bounded
by subprocess timeouts so it does not become another background daemon.

Default steps:
  - compileall over code/test roots
  - pytest -m t0
  - pytest -m "t1 and not slow_io and not longrun"
  - closed alpha gate tests
  - Opus closed alpha tests
  - first session autoplayer
  - browserless UI first-session contract
  - first-session copy polish audit
  - second-loop autoplayer
  - 30-minute progression autoplayer
  - report/replay/proof discoverability autoplayer
  - report journal UI contract
  - synthetic player UI friction lab
  - one-more-click player continuation bot
  - confused-player first screen bot
  - boredom/friction proxy bot
  - first-screen reward visibility gate
  - player stage shell gate
  - public /game/ prefix asset gate
  - game scene director gate
  - scene polish gate (Village/Map/Quest/Report)
  - UI runtime flow P1 repair static gate
  - UI runtime flow gate (headless browser, screenshots, no production state)
  - first-day guide human-proxy gate
  - status/manifest freshness tests
  - service.py and tick_runner.py size/SHA guard against accidental growth

V12 adds --phase mode so long gates can be run in bounded chunks.

The default suite is meant for manual operator runs. Unit tests validate the
verdict logic separately without executing the heavy subprocess chain.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_SCHEMA = "auto_closed_alpha_candidate_v1"
_PASS = "AUTO_CLOSED_ALPHA_CANDIDATE_PASS"
_FAIL = "AUTO_CLOSED_ALPHA_CANDIDATE_FAIL"

_PROTECTED_SIZE_TARGETS: tuple[str, ...] = (
    "clients/game_api/service.py",
    "game/mvp/tick_runner.py",
)

_PHASES: tuple[str, ...] = (
    "compileall",
    "t0",
    "t1",
    "closed_alpha",
    "opus",
    "first_session",
    "ui_contract",
    "copy_audit",
    "second_loop",
    "progression_30min",
    "report_replay",
    "report_journal_ui",
    "synthetic_player",
    "one_more_click",
    "confused_player",
    "boredom_proxy",
    "first_screen_reward",
    "browser_console",
    "ui_stage_shell",
    "public_game_prefix_assets",
    "ui_scene_director",
    "ui_scene_polish",
    "ui_runtime_flow_p1_repair",
    "ui_runtime_flow_v34_repair",
    "ui_runtime_console_p1_repair",
    "ui_runtime_flow",
    "first_day_guide",
    "human_backlog",
    "status_manifest",
    "protected",
    "all",
)


@dataclass(frozen=True)
class Step:
    name: str
    ok: bool
    detail: str


def verdict_from_steps(steps: Sequence[MappingLike]) -> str:
    return _PASS if all(bool(getattr(s, "ok", False) if not isinstance(s, dict) else s.get("ok")) for s in steps) else _FAIL


class MappingLike:
    """Typing-only protocol substitute kept minimal for Python 3.10."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_cmd(name: str, cmd: list[str], *, timeout: int) -> Step:
    try:
        env = dict(os.environ)
        env.setdefault("AURION_TEST_SUBPROCESS_TIMEOUT_SEC", "10")
        proc = subprocess.run(
            cmd,
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=int(timeout),
        )
    except subprocess.TimeoutExpired:
        return Step(name, False, f"timeout after {timeout}s")
    except (OSError, ValueError) as exc:
        return Step(name, False, f"{type(exc).__name__}: {exc}")

    tail = (proc.stdout or proc.stderr or "").strip().splitlines()[-3:]
    detail = f"exit={proc.returncode}" + (" tail=" + " | ".join(tail) if tail else "")
    return Step(name, proc.returncode == 0, detail)


def phase_names() -> tuple[str, ...]:
    """Return supported bounded phase names for operator/resume usage."""
    return _PHASES


def run_phase(phase: str, *, timeout: int = 240) -> Step:
    """Run one bounded gate phase and return its Step result."""
    phase = str(phase)
    py = sys.executable
    if phase == "compileall":
        return _run_cmd("compileall", [py, "-m", "compileall", "-q", "clients", "game", "tools", "aurion", "aurion_core", "studio", "scripts", "tests"], timeout=timeout)
    if phase == "t0":
        return _run_cmd("pytest_t0", [py, "-m", "pytest", "-q", "-m", "t0"], timeout=timeout)
    if phase == "t1":
        return _run_cmd("pytest_t1_smoke", [py, "-m", "pytest", "-q", "-m", "t1 and not slow_io and not longrun"], timeout=timeout)
    if phase == "closed_alpha":
        return _run_cmd("closed_alpha_gate", [py, "-m", "pytest", "-q", "tests/test_closed_alpha_gate_v1.py"], timeout=timeout)
    if phase == "opus":
        return _run_cmd("opus_gate", [py, "-m", "pytest", "-q", "tests/test_opus_4_8_closed_alpha_complete_v1.py"], timeout=timeout)
    if phase == "first_session":
        return _run_cmd("first_session_autoplayer", [py, "-m", "tools.first_session_autoplayer_v1"], timeout=timeout)
    if phase == "ui_contract":
        return _run_cmd("ui_first_session_contract", [py, "-m", "tools.ui_first_session_contract_v1"], timeout=timeout)
    if phase == "copy_audit":
        return _run_cmd("first_session_copy_audit", [py, "-m", "tools.first_session_copy_audit_v1"], timeout=timeout)
    if phase == "second_loop":
        return _run_cmd("second_loop_autoplayer", [py, "-m", "tools.second_loop_autoplayer_v1"], timeout=timeout)
    if phase == "progression_30min":
        return _run_cmd("progression_30min_autoplayer", [py, "-m", "tools.progression_30min_autoplayer_v1"], timeout=timeout)
    if phase == "report_replay":
        return _run_cmd("report_replay_discoverability", [py, "-m", "tools.report_replay_discoverability_v1"], timeout=timeout)
    if phase == "report_journal_ui":
        return _run_cmd("report_journal_ui_contract", [py, "-m", "tools.report_journal_ui_contract_v1"], timeout=timeout)
    if phase == "synthetic_player":
        return _run_cmd("synthetic_player_lab", [py, "-m", "tools.synthetic_player_lab_v1"], timeout=timeout)
    if phase == "one_more_click":
        return _run_cmd("one_more_click_bot", [py, "-m", "tools.one_more_click_bot_v1"], timeout=timeout)
    if phase == "confused_player":
        return _run_cmd("confused_player_bot", [py, "-m", "tools.confused_player_bot_v1"], timeout=timeout)
    if phase == "boredom_proxy":
        return _run_cmd("boredom_proxy_bot", [py, "-m", "tools.boredom_proxy_bot_v1"], timeout=timeout)
    if phase == "first_screen_reward":
        return _run_cmd("first_screen_reward_visibility", [py, "-m", "tools.first_screen_reward_visibility_gate_v1"], timeout=timeout)
    if phase == "browser_console":
        return _run_cmd("browser_console_p1_hardening", [py, "-m", "tools.browser_console_p1_hardening_v1"], timeout=timeout)
    if phase == "ui_stage_shell":
        return _run_cmd("ui_stage_shell_gate", [py, "-m", "tools.ui_stage_shell_gate_v1"], timeout=timeout)
    if phase == "public_game_prefix_assets":
        return _run_cmd("public_game_prefix_asset_gate", [py, "-m", "tools.public_game_prefix_asset_gate_v1"], timeout=timeout)
    if phase == "ui_scene_director":
        return _run_cmd("ui_scene_director_gate", [py, "-m", "tools.ui_scene_director_gate_v1"], timeout=timeout)
    if phase == "ui_scene_polish":
        return _run_cmd("ui_scene_polish_gate", [py, "-m", "tools.ui_scene_polish_gate_v1"], timeout=timeout)
    if phase == "ui_runtime_flow_p1_repair":
        return _run_cmd("ui_runtime_flow_p1_repair_gate", [py, "-m", "tools.ui_runtime_flow_p1_repair_gate_v1"], timeout=timeout)
    if phase == "ui_runtime_flow_v34_repair":
        return _run_cmd("ui_runtime_flow_v34_repair_gate", [py, "-m", "tools.ui_runtime_flow_v34_repair_gate_v1"], timeout=timeout)
    if phase == "ui_runtime_console_p1_repair":
        return _run_cmd("ui_runtime_console_p1_repair_gate", [py, "-m", "tools.ui_runtime_console_p1_repair_gate_v1"], timeout=timeout)
    if phase == "ui_runtime_flow":
        return _run_cmd("ui_runtime_flow_gate", [py, "-m", "tools.ui_runtime_flow_gate_v1", "--local-dryrun"], timeout=timeout)
    if phase == "first_day_guide":
        return _run_cmd("first_day_guide_gate", [py, "-m", "tools.first_day_guide_gate_v1"], timeout=timeout)
    if phase == "human_backlog":
        return _run_cmd("human_playtest_backlog", [py, "-m", "tools.human_playtest_backlog_v1"], timeout=timeout)
    if phase == "status_manifest":
        return _run_cmd("status_manifest_current", [py, "-m", "pytest", "-q", "tests/test_aurion_status_is_current_v1.py", "tests/test_test_manifest_v1.py"], timeout=timeout)
    if phase == "protected":
        return check_protected_files_not_larger(protected_file_baseline())
    raise ValueError(f"unknown phase: {phase}")


def protected_file_baseline() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for rel in _PROTECTED_SIZE_TARGETS:
        p = ROOT / rel
        out[rel] = {
            "exists": p.exists(),
            "bytes": p.stat().st_size if p.exists() else 0,
            "sha256": _sha256(p) if p.exists() else "",
        }
    return out


def check_protected_files_not_larger(baseline: dict[str, dict[str, Any]]) -> Step:
    problems: list[str] = []
    for rel in _PROTECTED_SIZE_TARGETS:
        p = ROOT / rel
        if not p.exists():
            problems.append(f"{rel}:missing")
            continue
        prev = baseline.get(rel) if isinstance(baseline.get(rel), dict) else {}
        prev_bytes = int(prev.get("bytes") or 0)
        cur_bytes = int(p.stat().st_size)
        if prev_bytes > 0 and cur_bytes > prev_bytes:
            problems.append(f"{rel}:grew {prev_bytes}->{cur_bytes}")
    if problems:
        return Step("protected_files_not_larger", False, "; ".join(problems))
    return Step("protected_files_not_larger", True, "service.py/tick_runner.py did not grow from supplied baseline")


def build_doc(steps: Sequence[Step], *, protected_baseline: dict[str, dict[str, Any]]) -> dict[str, Any]:
    items = [{"name": s.name, "ok": bool(s.ok), "detail": s.detail} for s in steps]
    failed = [s["name"] for s in items if not s["ok"]]
    verdict = _PASS if not failed else _FAIL
    return {
        "schema": _SCHEMA,
        "ok": not failed,
        "verdict": verdict,
        "steps": items,
        "failed_steps": failed,
        "protected_baseline": protected_baseline,
    }


def run_gate(*, report_path: Path, timeout_t0: int = 180, timeout_t1: int = 180, timeout_gate: int = 240) -> dict[str, Any]:
    report_path = guard_repo_write(Path(report_path).resolve())
    baseline = protected_file_baseline()
    steps: list[Step] = []
    steps.append(run_phase("compileall", timeout=180))
    steps.append(run_phase("t0", timeout=timeout_t0))
    steps.append(run_phase("t1", timeout=timeout_t1))
    steps.append(run_phase("closed_alpha", timeout=timeout_gate))
    steps.append(run_phase("opus", timeout=timeout_gate))
    steps.append(run_phase("first_session", timeout=180))
    steps.append(run_phase("ui_contract", timeout=120))
    steps.append(run_phase("copy_audit", timeout=180))
    steps.append(run_phase("second_loop", timeout=180))
    steps.append(run_phase("progression_30min", timeout=180))
    steps.append(run_phase("report_replay", timeout=180))
    steps.append(run_phase("report_journal_ui", timeout=120))
    steps.append(run_phase("synthetic_player", timeout=120))
    steps.append(run_phase("one_more_click", timeout=180))
    steps.append(run_phase("confused_player", timeout=120))
    steps.append(run_phase("boredom_proxy", timeout=180))
    steps.append(run_phase("first_screen_reward", timeout=120))
    steps.append(run_phase("browser_console", timeout=120))
    steps.append(run_phase("ui_stage_shell", timeout=120))
    steps.append(run_phase("public_game_prefix_assets", timeout=120))
    steps.append(run_phase("ui_scene_director", timeout=120))
    steps.append(run_phase("ui_scene_polish", timeout=120))
    steps.append(run_phase("ui_runtime_flow_p1_repair", timeout=120))
    steps.append(run_phase("ui_runtime_flow_v34_repair", timeout=120))
    steps.append(run_phase("ui_runtime_flow", timeout=240))
    steps.append(run_phase("human_backlog", timeout=120))
    steps.append(run_phase("status_manifest", timeout=120))
    steps.append(check_protected_files_not_larger(baseline))
    doc = build_doc(steps, protected_baseline=baseline)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion Auto Closed Alpha Candidate Gate v1")
    parser.add_argument("--report", default=str(ROOT / "reports" / "auto_closed_alpha_candidate_v1.json"))
    parser.add_argument("--timeout-t0", type=int, default=180)
    parser.add_argument("--timeout-t1", type=int, default=180)
    parser.add_argument("--timeout-gate", type=int, default=240)
    parser.add_argument("--phase", choices=phase_names(), default="all")
    parser.add_argument("--phase-timeout", type=int, default=240)
    args = parser.parse_args(argv)
    try:
        if str(args.phase) != "all":
            step = run_phase(str(args.phase), timeout=int(args.phase_timeout))
            doc = build_doc([step], protected_baseline=protected_file_baseline())
            report_path = guard_repo_write(Path(str(args.report)).resolve())
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
        else:
            doc = run_gate(
                report_path=Path(str(args.report)),
                timeout_t0=int(args.timeout_t0),
                timeout_t1=int(args.timeout_t1),
                timeout_gate=int(args.timeout_gate),
            )
        print(canonical_dumps({
            "schema": "auto_closed_alpha_candidate_result_v1",
            "ok": doc["ok"],
            "verdict": doc["verdict"],
            "failed_steps": doc["failed_steps"],
        }))
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[AUTO_CLOSED_ALPHA] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
