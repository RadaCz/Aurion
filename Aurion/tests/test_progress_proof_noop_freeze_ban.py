from __future__ import annotations

from aurion.ops.progress_proof_v1 import should_block_freeze_v1


def test_noop_freeze_blocked_without_progress() -> None:
    assert (
        should_block_freeze_v1(
            patch_writes_applied=0,
            patch_deletes_applied=0,
            delta_verdict="SAME",
        )
        is True
    )


def test_noop_freeze_allowed_with_progress() -> None:
    assert (
        should_block_freeze_v1(
            patch_writes_applied=0,
            patch_deletes_applied=0,
            delta_verdict="IMPROVED",
        )
        is False
    )


def test_non_noop_freeze_not_blocked_by_noop_gate() -> None:
    assert (
        should_block_freeze_v1(
            patch_writes_applied=1,
            patch_deletes_applied=0,
            delta_verdict="SAME",
        )
        is False
    )
