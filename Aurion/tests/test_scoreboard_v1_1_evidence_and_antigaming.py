from __future__ import annotations

from pathlib import Path

from aurion.ops.progress_proof_v1 import ProgressDelta
from aurion.tools.backlog_loop_cli import _enforce_progress_proof_v1
from aurion.tools.patch_bundle_apply import PatchApplyResult


def test_antigaming_direct_scoreboard_edit_deny_reason_precedes_not_improved(tmp_path: Path) -> None:
    """Integration wiring: anti-gaming must win over generic not-improved."""

    # Simulate a no-op patch that directly edits the scoreboard but does not touch reports/.
    patch_result = PatchApplyResult(
        writes_applied=0,
        deletes_applied=0,
        touched_files=("truth/scoreboard.json",),
        bundle_hash="b" * 64,
    )

    delta = ProgressDelta(
        verdict="SAME",
        improved=(),
        regressed=(),
        same=("metrics.pytest_pass_rate",),
        details=(),
    )

    new_verdict, deny_reason = _enforce_progress_proof_v1(
        verdict="FREEZE",
        success_criteria=("test_suite_pass", "scoreboard_no_regressions", "scoreboard_improved"),
        patch_result=patch_result,
        delta=delta,
        touched_files=patch_result.touched_files,
    )

    assert new_verdict in ("DENY", "NO_PROGRESS")
    assert deny_reason == "anti_gaming_scoreboard_direct_edit"
