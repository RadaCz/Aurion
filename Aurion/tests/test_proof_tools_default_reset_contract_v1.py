"""611 — Tool Runtime Hygiene: proof tools must succeed even with stale workdir.

Tests that portal_integration_proof_v1 handles stale state correctly:
  1. Stale workdir (pre-existing world.json from wrong seed) → reset_workdir=True clears it
  2. CLI subprocess with default flags → exit code 0
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_portal_proof_reset_clears_stale_workdir_v1(tmp_path: Path) -> None:
    """Portal proof with reset_workdir=True succeeds even when workdir contains stale state."""
    from tools.portal_integration_proof_v1 import run_proof

    workdir = tmp_path / "stale_wd"
    workdir.mkdir(parents=True)

    # Plant a deliberately broken world_config.json to simulate stale state.
    broken = {"schema": "world_config_v1", "dungeon": {"run_enabled": False}, "_stale": True}
    (workdir / "world_config.json").write_text(
        json.dumps(broken, sort_keys=True, ensure_ascii=False),
        encoding="utf-8",
    )
    # Also plant a fake world.json so init_workdir would be skipped if NOT reset.
    (workdir / "world.json").write_text("{}", encoding="utf-8")

    report_path = tmp_path / "portal_proof_reset.json"
    doc = run_proof(workdir=workdir, report_path=report_path, reset_workdir=True)

    assert doc.get("ok") is True, f"Portal proof failed after reset: {doc.get('failed_steps')}"
    assert (tmp_path / "portal_proof_reset.json").exists()


def test_portal_proof_cli_exit_code_zero_v1(tmp_path: Path) -> None:
    """Portal proof CLI default run resets stale workdir and exits 0."""
    workdir = tmp_path / "cli_wd"

    # Plant stale state to prove the default clears it.
    workdir.mkdir(parents=True)
    (workdir / "world_config.json").write_text(
        json.dumps(
            {"schema": "world_config_v1", "dungeon": {"run_enabled": False}, "_stale": True},
            sort_keys=True,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (workdir / "world.json").write_text("{}", encoding="utf-8")

    report = tmp_path / "portal_proof_cli.json"
    result = subprocess.run(
        [
            sys.executable,
            "tools/portal_integration_proof_v1.py",
            "--workdir", str(workdir),
            "--report", str(report),
            # NO --reset-workdir here — default behavior must reset on its own
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, (
        f"CLI exit code {result.returncode}\n"
        f"stdout: {result.stdout}\nstderr: {result.stderr}"
    )
    assert report.exists(), "CLI did not write report"
