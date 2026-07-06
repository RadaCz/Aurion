from __future__ import annotations

import json
from pathlib import Path

from aurion_core.autopatch import propose_for_all_auto_patch_items


def test_autopatch_generates_ops_policy_patch(tmp_path: Path) -> None:
    workdir = tmp_path / "workdir"
    items_dir = workdir / "backlog" / "items"
    ops_dir = workdir / "ops"
    items_dir.mkdir(parents=True)
    ops_dir.mkdir(parents=True)

    # Create an incomplete policy (missing keys)
    ops_dir.joinpath("policy.json").write_text(json.dumps({"schema": "organism_policy_v1"}, indent=2) + "\n", encoding="utf-8")

    item = {
        "schema": "backlog_item_v1",
        "id": "BL_INV_OPS_POLICY_FIELDS",
        "severity": "SOFT",
        "scope": "ops",
        "trigger": "INV_OPS_POLICY_FIELDS",
        "message": "Missing required policy fields.",
        "acceptance_tests": ["tests/test_autopatch_ops_policy_patch.py::test_autopatch_generates_ops_policy_patch"],
        "auto_plan": "auto_ops_policy_patch",
        "dependencies": [],
    }
    items_dir.joinpath("BL_INV_OPS_POLICY_FIELDS.json").write_text(json.dumps(item, indent=2) + "\n", encoding="utf-8")

    created = propose_for_all_auto_patch_items(workdir=workdir, truth_hash_value="th_dummy")
    assert created, "expected autopatch proposal"

    # Patch should exist in patch_queue/proposed
    p = created[0]
    patch = json.loads(p.read_text(encoding="utf-8"))
    assert patch["patch_kind"] == "ops"
    ops_write = [op for op in patch["operations"] if op.get("op") == "write_json" and op.get("path") == "ops/policy.json"]
    assert ops_write, "expected ops/policy.json write_json operation"
