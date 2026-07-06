from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _run_scoreboard(*, work_root: Path, mode: str) -> dict:
    rr = _repo_root()
    cmd = [
        sys.executable,
        "-m",
        "tools.scoreboard_verify",
        "--work-root",
        str(work_root),
        "--seed",
        "1",
        "--mode",
        str(mode),
    ]
    p = subprocess.run(cmd, cwd=str(rr), capture_output=True, text=True)
    assert p.returncode == 0, (p.stdout + "\n" + p.stderr)
    return json.loads(p.stdout)


def test_scoreboard_includes_objective_reasons_and_is_deterministic_v1() -> None:
    with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
        w1 = Path(d1) / "work"
        w2 = Path(d2) / "work"

        s1 = _run_scoreboard(work_root=w1, mode="ship")
        s2 = _run_scoreboard(work_root=w2, mode="ship")

        assert "objective_reasons" in s1
        assert isinstance(s1["objective_reasons"], dict)

        # Determinism: reasons (and required objective set) must be identical on a clean work_root.
        assert s1["ship_required_objectives"] == s2["ship_required_objectives"]
        assert s1["objective_reasons"] == s2["objective_reasons"]

        # Ship must be green on a clean work_root.
        assert bool(s1.get("ship_required_objectives_ok")) is True
        assert bool(s2.get("ship_required_objectives_ok")) is True
