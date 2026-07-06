from __future__ import annotations

import pytest

from aurion_core.patch_spec import validate_patch_dict


def test_schema_patch_requires_migrations_and_acceptance_tests() -> None:
    patch = {
        "schema": "patch_spec_v1",
        "patch_id": "schema_999_test",
        "patch_kind": "schema",
        "input_truth_hash": "deadbeef",
        "expected_truth_hash": None,
        "expected_invariants": ["INV_TRUTH_SCHEMA"],
        "rollback": {"kind": "snapshot"},
        # missing migrations + acceptance_tests
    }
    with pytest.raises(ValueError):
        validate_patch_dict(patch)

    patch["migrations"] = {"from": 1, "to": 2, "steps": []}
    with pytest.raises(ValueError):
        validate_patch_dict(patch)

    patch["acceptance_tests"] = ["tests/test_truth_schema_governance.py::test_truth_schema_governance"]
    # now should be ok
    validate_patch_dict(patch)
