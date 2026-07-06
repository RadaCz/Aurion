from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


def _read_bytes(path: Path) -> bytes:
    return path.read_bytes()


def _write_pytest_evidence(work_root: Path) -> None:
    (work_root / ".aurion" / "status").mkdir(parents=True, exist_ok=True)
    (work_root / ".aurion" / "status" / "pytest_evidence.json").write_text(
        json.dumps(
            {
                "schema": "pytest_evidence_v2",
                "collected": 1,
                "passed": 1,
                "failed": 0,
                "skipped": 0,
                "errors": 0,
            },
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )


def test_scoreboard_verify_bootstraps_clean_work_root_deterministically() -> None:
    repo_root = Path(__file__).resolve().parents[1]

    def run_once(tmpdir: str) -> Path:
        work_root = Path(tmpdir) / "work"
        _write_pytest_evidence(work_root)
        cmd = [
            sys.executable,
            "-m",
            "tools.scoreboard_verify",
            "--work-root",
            str(work_root),
            "--seed",
            "1",
        ]
        p = subprocess.run(cmd, cwd=str(repo_root), capture_output=True, text=True)
        assert p.returncode == 0, (p.stdout + "\n" + p.stderr)
        return work_root

    with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
        w1 = run_once(d1)
        w2 = run_once(d2)

        # Required: studio trust gate ok true and scoreboard reports_required_ok true.
        rep1 = json.loads((w1 / "reports" / "studio_trust_gate_proof.json").read_text(encoding="utf-8"))
        assert rep1.get("ok") is True
        sb1 = json.loads((w1 / "truth" / "scoreboard.json").read_text(encoding="utf-8"))
        assert sb1.get("reports_required_ok") is True

        # Determinism: byte-identical truth + reports between clean runs with the same seed.
        for name in sorted((w1 / "reports").glob("*.json")):
            p1 = name
            p2 = w2 / "reports" / name.name
            assert p2.exists()
            assert _read_bytes(p1) == _read_bytes(p2)
        assert _read_bytes(w1 / "truth" / "scoreboard.json") == _read_bytes(w2 / "truth" / "scoreboard.json")