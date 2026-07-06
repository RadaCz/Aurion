from __future__ import annotations

import tempfile
from pathlib import Path

from aurion_core.canonical_json import canonical_dumps


def test_scoreboard_verify_fails_if_report_missing_required_fields() -> None:
    from tools.scoreboard_verify import _sha256_bytes, _validate_required_reports

    with tempfile.TemporaryDirectory() as d:
        work_root = Path(d).resolve()
        (work_root / "reports").mkdir(parents=True, exist_ok=True)
        (work_root / ".aurion" / "status").mkdir(parents=True, exist_ok=True)

        # Report missing V2 fields: generated_by, schema_version, inputs_hash.
        report_rel = "reports/pytest_evidence.json"
        report_p = work_root / report_rel
        report_p.write_text(canonical_dumps({"schema": "pytest_evidence_v2", "ok": True}), encoding="utf-8")

        # Collectors run status present (otherwise validate would fail earlier).
        status_rel = ".aurion/status/last_collectors_run.json"
        status_p = work_root / status_rel
        status_payload = {
            "schema": "last_collectors_run_v1",
            "run_id": "0" * 64,
            "reports": [{"path": report_rel, "sha256": _sha256_bytes(report_p.read_bytes())}],
        }
        status_p.write_text(canonical_dumps(status_payload), encoding="utf-8")

        required_ok, issues = _validate_required_reports(work_root=work_root, required=[(report_rel, "pytest_evidence_v2")])
        assert required_ok is False
        assert any(isinstance(it, dict) and it.get("status") == "missing_generated_by" for it in issues)


def test_scoreboard_verify_fails_if_report_missing_schema_version() -> None:
    from tools.scoreboard_verify import _sha256_bytes, _validate_required_reports

    with tempfile.TemporaryDirectory() as d:
        work_root = Path(d).resolve()
        (work_root / "reports").mkdir(parents=True, exist_ok=True)
        (work_root / ".aurion" / "status").mkdir(parents=True, exist_ok=True)

        report_rel = "reports/pytest_evidence.json"
        report_p = work_root / report_rel
        report_p.write_text(
            canonical_dumps(
                {
                    "schema": "pytest_evidence_v2",
                    "ok": True,
                    "generated_by": "tools/pytest_evidence_export.py",
                    "inputs_hash": "0" * 64,
                }
            ),
            encoding="utf-8",
        )

        status_p = work_root / ".aurion" / "status" / "last_collectors_run.json"
        status_payload = {
            "schema": "last_collectors_run_v1",
            "run_id": "0" * 64,
            "reports": [{"path": report_rel, "sha256": _sha256_bytes(report_p.read_bytes())}],
        }
        status_p.write_text(canonical_dumps(status_payload), encoding="utf-8")

        required_ok, issues = _validate_required_reports(work_root=work_root, required=[(report_rel, "pytest_evidence_v2")])
        assert required_ok is False
        assert any(isinstance(it, dict) and it.get("status") == "missing_schema_version" for it in issues)


def test_scoreboard_verify_requires_belief_summary_report_fields() -> None:
    from tools.scoreboard_verify import _sha256_bytes, _validate_required_reports

    with tempfile.TemporaryDirectory() as d:
        work_root = Path(d).resolve()
        (work_root / "reports").mkdir(parents=True, exist_ok=True)
        (work_root / ".aurion" / "status").mkdir(parents=True, exist_ok=True)

        report_rel = "reports/player_belief_summary.json"
        report_p = work_root / report_rel
        report_p.write_text(canonical_dumps({"schema": "player_belief_summary_v1", "ok": True}), encoding="utf-8")

        status_p = work_root / ".aurion" / "status" / "last_collectors_run.json"
        status_payload = {
            "schema": "last_collectors_run_v1",
            "run_id": "0" * 64,
            "reports": [{"path": report_rel, "sha256": _sha256_bytes(report_p.read_bytes())}],
        }
        status_p.write_text(canonical_dumps(status_payload), encoding="utf-8")

        required_ok, issues = _validate_required_reports(work_root=work_root, required=[(report_rel, "player_belief_summary_v1")])
        assert required_ok is False
        assert any(isinstance(it, dict) and it.get("status") == "missing_generated_by" for it in issues)
