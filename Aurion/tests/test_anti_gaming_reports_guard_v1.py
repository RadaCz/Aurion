from __future__ import annotations


def test_anti_gaming_reports_direct_edit_requires_generator_tool_touch() -> None:
    from aurion.ops.progress_proof_v1 import anti_gaming_reports_direct_edit_violation_v2

    touched_files = (
        "reports/pytest_evidence.json",
        "README.md",
    )
    assert anti_gaming_reports_direct_edit_violation_v2(touched_files=touched_files) is True


def test_anti_gaming_reports_direct_edit_allows_if_generator_touched() -> None:
    from aurion.ops.progress_proof_v1 import anti_gaming_reports_direct_edit_violation_v2

    touched_files = (
        "reports/pytest_evidence.json",
        "tools/pytest_evidence_export.py",
    )
    assert anti_gaming_reports_direct_edit_violation_v2(touched_files=touched_files) is False
