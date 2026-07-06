from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _run_collector(repo_root: Path, work_root: Path, module: str) -> None:
    cmd = [sys.executable, "-m", module, "--work-root", str(work_root)]
    if module == "tools.game_funloop_proof":
        cmd += ["--seed", "1"]
    p = subprocess.run(cmd, cwd=str(repo_root), capture_output=True, text=True)
    assert p.returncode == 0, (p.stdout + "\n" + p.stderr)


def _read_canonical(path: Path) -> str:
    # Compare canonical JSON bytes. The collectors are responsible for canonical dumps.
    return path.read_text(encoding="utf-8")


def test_scoreboard_collectors_smoke_deterministic(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]

    w1 = tmp_path / "w1"
    w2 = tmp_path / "w2"
    w1.mkdir(parents=True)
    w2.mkdir(parents=True)

    # pytest_evidence_export reads the last-run status from .aurion/status.
    # Provide a deterministic status file in both work roots.
    for w in (w1, w2):
        (w / ".aurion" / "status").mkdir(parents=True)
        (w / ".aurion" / "status" / "pytest_evidence.json").write_text(
            json.dumps(
                {
                    "schema": "pytest_evidence_v2",
                    "collected": 10,
                    "passed": 10,
                    "failed": 0,
                    "skipped": 0,
                    "errors": 0,
                },
                sort_keys=True,
                indent=2,
            ),
            encoding="utf-8",
        )

    modules = [
        "tools.nondeterminism_report_export",
        "tools.pytest_evidence_export",
        "tools.studio_receipt_proof",
        "tools.game_onboarding_smoke",
        "tools.game_funloop_proof",
    ]

    for m in modules:
        _run_collector(repo_root, w1, m)
        _run_collector(repo_root, w2, m)

    r1 = w1 / "reports"
    r2 = w2 / "reports"
    assert r1.exists() and r2.exists()

    expected = {
        "pytest_evidence.json",
        "studio_receipt_proof.json",
        "game_onboarding_smoke.json",
        "nondeterminism_report.json",
        "game_funloop_proof.json",
    }
    got1 = {p.name for p in r1.glob("*.json")}
    got2 = {p.name for p in r2.glob("*.json")}
    assert expected.issubset(got1)
    assert expected.issubset(got2)

    for name in sorted(expected):
        b1 = _read_canonical(r1 / name)
        b2 = _read_canonical(r2 / name)
        assert b1 == b2, f"Collector output not deterministic for {name}"

        # Also validate JSON is parseable.
        assert isinstance(json.loads(b1), dict)
