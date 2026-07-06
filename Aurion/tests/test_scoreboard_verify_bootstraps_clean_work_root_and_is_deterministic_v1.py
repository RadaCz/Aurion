from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _run_scoreboard_verify(*, work_root: Path, seed: int) -> None:
    rr = _repo_root()
    cmd = [sys.executable, "-m", "tools.scoreboard_verify", "--work-root", str(work_root), "--seed", str(int(seed))]
    r = subprocess.run(cmd, cwd=str(rr), capture_output=True, text=True)
    assert r.returncode == 0, (
        "scoreboard_verify should PASS on a clean work_root\n"
        f"returncode={r.returncode}\n"
        f"stdout=\n{r.stdout}\n"
        f"stderr=\n{r.stderr}\n"
    )


def _read_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def test_scoreboard_verify_bootstraps_clean_work_root_and_is_deterministic_v1() -> None:
    rr = _repo_root()
    _ = rr  # silence lint; ensures repo root resolves

    with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
        w1 = Path(d1)
        w2 = Path(d2)

        _run_scoreboard_verify(work_root=w1, seed=1)
        _run_scoreboard_verify(work_root=w2, seed=1)

        # Required artifacts must exist and be ok:true
        r1_smoke = w1 / "reports" / "studio_mvp_smoke.json"
        r1_trust = w1 / "reports" / "studio_trust_gate_proof.json"
        t1 = w1 / "truth" / "scoreboard.json"
        assert r1_smoke.exists(), "missing reports/studio_mvp_smoke.json"
        assert r1_trust.exists(), "missing reports/studio_trust_gate_proof.json"
        assert t1.exists(), "missing truth/scoreboard.json"

        j_smoke = _read_json(r1_smoke)
        j_trust = _read_json(r1_trust)
        j_truth = _read_json(t1)
        assert j_smoke.get("ok") is True
        assert j_trust.get("ok") is True

        # The truth bundle must include an objective signal for required reports.
        assert j_truth.get("reports_required_ok") is True

        # Determinism guard: selected bytes must match between two clean work_roots.
        compare_rel = [
            Path("reports/studio_mvp_smoke.json"),
            Path("reports/studio_trust_gate_proof.json"),
            Path("truth/scoreboard.json"),
        ]

        for rel in compare_rel:
            b1 = (w1 / rel).read_bytes()
            b2 = (w2 / rel).read_bytes()
            assert b1 == b2, f"Non-deterministic bytes for {rel}"
