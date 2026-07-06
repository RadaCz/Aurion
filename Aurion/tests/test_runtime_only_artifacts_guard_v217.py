from __future__ import annotations


class _DummyDelta:
    regressed = ()
    improved = ("x",)
    verdict = "IMPROVED"


def test_patch_touching_reports_is_denied_as_runtime_only() -> None:
    from aurion.tools.backlog_loop_cli import _enforce_progress_proof_v1

    verdict, reason = _enforce_progress_proof_v1(
        verdict="FREEZE",
        success_criteria=(),
        patch_result=None,
        delta=_DummyDelta(),
        touched_files=("reports/pytest_evidence.json",),
    )
    assert verdict == "NO_PROGRESS"
    assert reason == "reports_are_runtime_only"


def test_patch_touching_status_is_denied_as_runtime_only() -> None:
    from aurion.tools.backlog_loop_cli import _enforce_progress_proof_v1

    verdict, reason = _enforce_progress_proof_v1(
        verdict="FREEZE",
        success_criteria=(),
        patch_result=None,
        delta=_DummyDelta(),
        touched_files=(".aurion/status/last_collectors_run.json",),
    )
    assert verdict == "NO_PROGRESS"
    assert reason == "status_is_runtime_only"
