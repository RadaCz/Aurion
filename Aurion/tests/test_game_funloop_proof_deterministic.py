from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def test_game_funloop_proof_is_deterministic(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]

    w1 = tmp_path / "w1"
    w2 = tmp_path / "w2"
    w1.mkdir()
    w2.mkdir()

    cmd1 = [sys.executable, "-m", "tools.game_funloop_proof", "--work-root", str(w1), "--seed", "1"]
    cmd2 = [sys.executable, "-m", "tools.game_funloop_proof", "--work-root", str(w2), "--seed", "1"]

    p1 = subprocess.run(cmd1, cwd=str(root), capture_output=True, text=True)
    assert p1.returncode == 0, (p1.stdout + "\n" + p1.stderr)

    p2 = subprocess.run(cmd2, cwd=str(root), capture_output=True, text=True)
    assert p2.returncode == 0, (p2.stdout + "\n" + p2.stderr)

    b1 = (w1 / "reports" / "game_funloop_proof.json").read_bytes()
    b2 = (w2 / "reports" / "game_funloop_proof.json").read_bytes()
    assert b1 == b2
