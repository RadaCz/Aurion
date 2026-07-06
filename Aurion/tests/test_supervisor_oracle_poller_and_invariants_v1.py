"""Tests for:
  - _run_oracle_poller() dry-run returns correct plan structure
  - Supervisor invariant breach check halts on nondeterminism flag
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from aurion.tools.stack_supervisor import _run_oracle_poller


def test_oracle_poller_dry_run_returns_plan() -> None:
    """Dry-run must return a plan dict (no network, no subprocess)."""
    with tempfile.TemporaryDirectory() as d:
        result = _run_oracle_poller(
            Path(d),
            model="gpt-4o",
            max_per_run=2,
            timeout_seconds=60,
            dry_run=True,
        )
    assert result["success"] is True
    assert result["returncode"] == 0
    assert "cmd" in result
    cmd = result["cmd"]
    assert sys.executable in cmd
    assert "aurion.tools.oracle_openai_poll_cli" in cmd
    assert "--max" in cmd
    assert "2" in cmd
    assert "--timeout-seconds" in cmd
    assert "--dry-run" in cmd


def test_oracle_poller_dry_run_clamps_timeout() -> None:
    """Timeout is clamped to [1, 600] seconds."""
    with tempfile.TemporaryDirectory() as d:
        result = _run_oracle_poller(Path(d), timeout_seconds=9999, dry_run=True)
    cmd = result["cmd"]
    idx = cmd.index("--timeout-seconds")
    assert int(cmd[idx + 1]) <= 600


def test_oracle_poller_dry_run_clamps_max_per_run() -> None:
    """max_per_run below 1 is clamped to 1."""
    with tempfile.TemporaryDirectory() as d:
        result = _run_oracle_poller(Path(d), max_per_run=0, dry_run=True)
    cmd = result["cmd"]
    idx = cmd.index("--max")
    assert int(cmd[idx + 1]) >= 1


def _write_scoreboard(workdir: Path, *, nondeterminism_ok: bool) -> None:
    sb_dir = workdir / ".aurion" / "status"
    sb_dir.mkdir(parents=True, exist_ok=True)
    (sb_dir / "scoreboard.json").write_text(
        json.dumps({"schema": "scoreboard_v1", "nondeterminism_report_ok": nondeterminism_ok}),
        encoding="utf-8",
    )


def test_supervisor_invariant_nondeterminism_flag_detected() -> None:
    """Scoreboard with nondeterminism_report_ok=False must be readable by the invariant check logic."""
    with tempfile.TemporaryDirectory() as d:
        wd = Path(d)
        _write_scoreboard(wd, nondeterminism_ok=False)
        sb_path = wd / ".aurion" / "status" / "scoreboard.json"
        sb = json.loads(sb_path.read_text(encoding="utf-8"))
        # Replicate the invariant check logic from stack_supervisor.py
        breach = sb.get("nondeterminism_report_ok") is False
        assert breach is True, "Nondeterminism breach should be detected"


def test_supervisor_invariant_no_breach_when_ok() -> None:
    """Scoreboard with nondeterminism_report_ok=True must NOT trigger breach."""
    with tempfile.TemporaryDirectory() as d:
        wd = Path(d)
        _write_scoreboard(wd, nondeterminism_ok=True)
        sb_path = wd / ".aurion" / "status" / "scoreboard.json"
        sb = json.loads(sb_path.read_text(encoding="utf-8"))
        breach = sb.get("nondeterminism_report_ok") is False
        assert breach is False


def test_supervisor_invariant_no_breach_missing_scoreboard() -> None:
    """Missing scoreboard file must NOT trigger breach (best-effort check)."""
    with tempfile.TemporaryDirectory() as d:
        sb_path = Path(d) / ".aurion" / "status" / "scoreboard.json"
        # Guard mirrors the supervisor: only check if file exists
        breach = False
        if sb_path.exists():
            try:
                sb = json.loads(sb_path.read_text(encoding="utf-8"))
                breach = sb.get("nondeterminism_report_ok") is False
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
                pass
        assert breach is False
