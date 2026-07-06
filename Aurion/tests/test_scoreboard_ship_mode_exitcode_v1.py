from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _run_scoreboard(*, repo_root: Path, work_root: Path) -> subprocess.CompletedProcess[str]:
    cmd = [
        sys.executable,
        "-m",
        "tools.scoreboard_verify",
        "--work-root",
        str(work_root),
        "--seed",
        "1",
        "--mode",
        "ship",
    ]
    return subprocess.run(cmd, cwd=str(repo_root), capture_output=True, text=True)


def test_ship_mode_exitcode_and_determinism(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"

    p1 = _run_scoreboard(repo_root=repo_root, work_root=work_root)
    assert p1.returncode == 0, (p1.stdout + "\n" + p1.stderr)

    truth = work_root / "truth" / "scoreboard.json"
    assert truth.exists() and truth.is_file()

    # Determinism: running again should yield identical stdout and identical truth bytes.
    b1 = truth.read_bytes()
    p2 = _run_scoreboard(repo_root=repo_root, work_root=work_root)
    assert p2.returncode == 0, (p2.stdout + "\n" + p2.stderr)
    b2 = truth.read_bytes()
    assert p1.stdout == p2.stdout
    assert b1 == b2

    # Exit code must reflect ship-required objectives + required reports.
    # Corrupt a ship-required report (without updating status hashes) -> returncode must become 1.
    rep = work_root / "reports" / "game_mvp_ready_validation.json"
    obj = json.loads(rep.read_text(encoding="utf-8"))
    assert isinstance(obj, dict)
    obj["ok"] = False
    rep.write_text(json.dumps(obj, sort_keys=True, indent=2), encoding="utf-8")

    p3 = _run_scoreboard(repo_root=repo_root, work_root=work_root)
    assert p3.returncode == 1, (p3.stdout + "\n" + p3.stderr)
