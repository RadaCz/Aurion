from __future__ import annotations

from aurion.tools.oracle_loop_guard import (
    decide_oracle_accept_patch,
    record_oracle_patch_response,
)


def test_oracle_same_patch_guard_allows_n_then_blocks() -> None:
    state: dict = {"by_request": {}, "by_diff": {}, "by_diff_bundle": {}, "by_diff_bundle_first": {}}
    diff_hash = "diff_x"
    bundle_hash = "bundle_y"

    # max_same_bundle=2 means allow two identical patch bundles, block on the third.
    d1 = decide_oracle_accept_patch(state=state, diff_hash=diff_hash, bundle_hash=bundle_hash, max_same_bundle=2)
    assert d1.allowed
    state = record_oracle_patch_response(state=state, request_id="r1", diff_hash=diff_hash, bundle_hash=bundle_hash)

    d2 = decide_oracle_accept_patch(state=state, diff_hash=diff_hash, bundle_hash=bundle_hash, max_same_bundle=2)
    assert d2.allowed
    state = record_oracle_patch_response(state=state, request_id="r2", diff_hash=diff_hash, bundle_hash=bundle_hash)

    d3 = decide_oracle_accept_patch(state=state, diff_hash=diff_hash, bundle_hash=bundle_hash, max_same_bundle=2)
    assert not d3.allowed


def test_oracle_dedup_first_seen_mapping_is_stable() -> None:
    state: dict = {"by_request": {}, "by_diff": {}, "by_diff_bundle": {}, "by_diff_bundle_first": {}}
    diff_hash = "diff_a"
    bundle_hash = "bundle_b"

    state = record_oracle_patch_response(state=state, request_id="first", diff_hash=diff_hash, bundle_hash=bundle_hash)
    state = record_oracle_patch_response(state=state, request_id="second", diff_hash=diff_hash, bundle_hash=bundle_hash)

    first_map = state["by_diff_bundle_first"][diff_hash]
    assert first_map[bundle_hash] == "first"
