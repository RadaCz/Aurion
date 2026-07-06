from __future__ import annotations
import pytest

pytestmark = [pytest.mark.gate]

import subprocess
import sys
from pathlib import Path

def _run_phase9(root: Path, workdir: Path) -> int:
    cmd = [sys.executable, "-m", "tools.phase9_invariant_gate", "--workdir", str(workdir)]
    p = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True)
    # Print tails on failure to make triage deterministic.
    if p.returncode != 0:
        sys.stdout.write((p.stdout or "")[-2000:])
        sys.stderr.write((p.stderr or "")[-2000:])
    return int(p.returncode)

def test_phase9_invariant_gate_passes_on_empty_workdir(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    (tmp_path / "ops").mkdir(parents=True, exist_ok=True)
    rc = _run_phase9(root, tmp_path)
    assert rc == 0

def test_phase9_invariant_gate_fails_on_invalid_truth_json(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    (tmp_path / "ops").mkdir(parents=True, exist_ok=True)
    # Invalid JSON => invariant_runner marks schema failure and hard_ok=false.
    (tmp_path / "world.json").write_text("{", encoding="utf-8")
    rc = _run_phase9(root, tmp_path)
    assert rc == 2
