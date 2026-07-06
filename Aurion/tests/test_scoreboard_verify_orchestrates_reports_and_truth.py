from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def test_scoreboard_verify_writes_reports_and_truth_deterministically(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    work_root = tmp_path / "work"
    (work_root / ".aurion" / "status").mkdir(parents=True)

    # Provide deterministic pytest status evidence.
    (work_root / ".aurion" / "status" / "pytest_evidence.json").write_text(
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

    cmd = [
        sys.executable,
        "-m",
        "tools.scoreboard_verify",
        "--work-root",
        str(work_root),
        "--seed",
        "1",
    ]

    p1 = subprocess.run(cmd, cwd=str(repo_root), capture_output=True, text=True)
    assert p1.returncode in (0, 1), (p1.stdout + "\n" + p1.stderr)

    truth = work_root / "truth" / "scoreboard.json"
    assert truth.exists() and truth.is_file()

    reports_dir = work_root / "reports"
    assert reports_dir.exists() and reports_dir.is_dir()

    expected = {
        "pytest_evidence.json",
        "studio_receipt_proof.json",
        "studio_full_order_e2e_proof.json",
        "game_onboarding_smoke.json",
        "game_portal_onboarding.json",
        "game_mvp_ready_validation.json",
        "nondeterminism_report.json",
        "game_funloop_proof.json",
    }
    got = {p.name for p in reports_dir.glob("*.json")}
    assert expected.issubset(got)

    # Onboarding payload must exist and match report sha.
    onboard_report = _read_json(work_root / "reports" / "game_portal_onboarding.json")
    assert isinstance(onboard_report, dict)
    assert onboard_report.get("schema") == "game_portal_onboarding_v1"
    payload_rel = onboard_report.get("payload_path")
    payload_sha = onboard_report.get("payload_sha256")
    assert payload_rel == "artifacts/portal_onboarding.json"
    assert isinstance(payload_sha, str) and len(payload_sha) == 64
    payload_path = work_root / "game" / "out" / "artifacts" / "portal_onboarding.json"
    assert payload_path.exists() and payload_path.is_file()
    assert _sha256(payload_path) == payload_sha

    # MVP_READY validation proof must exist and be ok:true (contract-driven check).
    mvp_ready_report = _read_json(work_root / "reports" / "game_mvp_ready_validation.json")
    assert isinstance(mvp_ready_report, dict)
    assert mvp_ready_report.get("schema") == "game_mvp_ready_validation_v1"
    assert mvp_ready_report.get("ok") is True

    # Studio full order e2e proof must exist (ok may depend on local Studio surface).
    studio_full_report = _read_json(work_root / "reports" / "studio_full_order_e2e_proof.json")
    assert isinstance(studio_full_report, dict)
    assert studio_full_report.get("schema") == "studio_full_order_e2e_proof_v1"

    sb = _read_json(truth)
    # v216+ bumped scoreboard schema to v1_2
    assert sb.get("schema") in ("scoreboard_v1_2",)
    # The orchestrator returns 0 only if all required reports are present and ok:true.
    # In minimal CI environments the game funloop may legitimately report ok:false,
    # in which case the tool returns 1 but MUST still write a deterministic scoreboard.
    assert sb.get("reports_required_ok") is (p1.returncode == 0)
    assert isinstance(sb.get("computed_from"), list)

    # computed_from must match hashes of reports/*.json (sorted by path in tool).
    computed_from = sb.get("computed_from")
    assert isinstance(computed_from, list)
    by_path: Dict[str, str] = {}
    for item in computed_from:
        assert isinstance(item, dict)
        path = item.get("path")
        sha = item.get("sha256")
        assert isinstance(path, str)
        assert isinstance(sha, str)
        by_path[path] = sha

    for name in sorted(expected):
        rel = f"reports/{name}"
        assert rel in by_path
        assert by_path[rel] == _sha256(work_root / rel)

    # Determinism: running again should produce identical truth bytes.
    b1 = truth.read_bytes()
    p2 = subprocess.run(cmd, cwd=str(repo_root), capture_output=True, text=True)
    assert p2.returncode == p1.returncode, (p2.stdout + "\n" + p2.stderr)
    b2 = truth.read_bytes()
    assert b1 == b2
