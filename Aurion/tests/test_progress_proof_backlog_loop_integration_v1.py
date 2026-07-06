from __future__ import annotations

from pathlib import Path


def test_backlog_loop_progress_proof_wiring_names() -> None:
    """Integration guard: backlog loop must use the real Progress Proof API.

    This test fails if someone reintroduces stale import names or wrong kwarg names.
    """

    repo_root = Path(__file__).resolve().parents[1]
    p = repo_root / "aurion" / "tools" / "backlog_loop_cli.py"
    src = p.read_text(encoding="utf-8")

    # Must-use names
    assert "delta_v1" in src
    assert "should_block_freeze_v1" in src
    assert "write_truth_scoreboard_v1(workdir=" in src
    assert "write_truth_scoreboard_delta_v1(workdir=" in src

    # Stale names must not return
    assert "compute_progress_delta_v1" not in src
    assert "delta_to_dict_v1" in src  # helper exists in progress_proof_v1
    assert "should_allow_freeze_v1" not in src


def test_backlog_loop_blocks_noop_freeze_when_delta_same() -> None:
    """NO-OP patch + delta SAME must not be allowed to end as FREEZE."""

    from aurion.ops.progress_proof_v1 import delta_v1
    from aurion.tools.backlog_loop_cli import _enforce_progress_proof_v1

    before = {
        "schema": "scoreboard_v1",
        "version": "v1",
        "updated_by": "unit_test",
        "metrics": {"core_smoke_pass": 1, "nondeterminism_report_ok": 1},
        "objectives": {},
    }
    after = {
        "schema": "scoreboard_v1",
        "version": "v1",
        "updated_by": "unit_test",
        "metrics": {"core_smoke_pass": 1, "nondeterminism_report_ok": 1},
        "objectives": {},
    }

    delta = delta_v1(before=before, after=after)

    class _PatchResult:
        writes_applied = 0
        deletes_applied = 0

    new_verdict, deny_reason = _enforce_progress_proof_v1(
        verdict="FREEZE",
        success_criteria=[],
        patch_result=_PatchResult(),
        delta=delta,
    )

    assert new_verdict != "FREEZE"
    assert new_verdict == "NO_PROGRESS"
    assert deny_reason == "noop_without_improved"


def test_backlog_loop_runtime_only_checks_still_trigger_with_touched_files() -> None:
    """Runtime-only enforcement must still work when touched_files are provided.

    This protects the v217 runtime-only wall from being accidentally bypassed by a
    helper signature/wiring regression.
    """

    from aurion.ops.progress_proof_v1 import delta_v1
    from aurion.tools.backlog_loop_cli import _enforce_progress_proof_v1

    before = {
        "schema": "scoreboard_v1",
        "version": "v1",
        "updated_by": "unit_test",
        "metrics": {"core_smoke_pass": 1, "nondeterminism_report_ok": 1},
        "objectives": {},
    }
    after = {
        "schema": "scoreboard_v1",
        "version": "v1",
        "updated_by": "unit_test",
        "metrics": {"core_smoke_pass": 1, "nondeterminism_report_ok": 1},
        "objectives": {},
    }
    delta = delta_v1(before=before, after=after)

    # reports/ is runtime-only
    v1, r1 = _enforce_progress_proof_v1(
        verdict="FREEZE",
        success_criteria=[],
        patch_result=None,
        delta=delta,
        touched_files=("reports/hack.json",),
    )
    assert v1 == "NO_PROGRESS"
    assert r1 == "reports_are_runtime_only"

    # .aurion/status/ is runtime-only
    v2, r2 = _enforce_progress_proof_v1(
        verdict="FREEZE",
        success_criteria=[],
        patch_result=None,
        delta=delta,
        touched_files=(".aurion/status/last_collectors_run.json",),
    )
    assert v2 == "NO_PROGRESS"
    assert r2 == "status_is_runtime_only"
