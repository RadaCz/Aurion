from __future__ import annotations

import json
from pathlib import Path

from aurion_core.autopatch import propose_for_all_auto_patch_items
from aurion_core.truth import TruthContract, truth_hash


def test_autopatch_can_propose_schema_patch_for_truth_schema_failure(tmp_path: Path) -> None:
    workdir = tmp_path / "workdir"
    (workdir / "backlog" / "items").mkdir(parents=True, exist_ok=True)
    (workdir / "patch_queue" / "proposed").mkdir(parents=True, exist_ok=True)

    # Create minimal truth files so truth_hash is stable.
    # Only files that exist are included in the bundle.
    (workdir / "world.json").write_text(json.dumps({"schema": "world_v1", "schema_version": 1, "tick": 0, "seed": 1}, sort_keys=True) + "\n", encoding="utf-8")
    (workdir / "players.json").write_text(json.dumps({"schema": "players_v1", "schema_version": 1, "players": {}}, sort_keys=True) + "\n", encoding="utf-8")

    th = truth_hash(workdir, TruthContract.v1())

    # Backlog item that should trigger schema autopatch proposal (still needs approval to promote).
    item = {
        "schema": "backlog_item_v1",
        "id": "BL_INV_TRUTH_SCHEMA_TEST",
        "severity": "HARD",
        "scope": "truth",
        "trigger": "INV_TRUTH_SCHEMA",
        "message": "truth schema failed",
        "acceptance_tests": ["tests/test_truth_schema_governance.py"],
        "auto_plan": "auto_schema_patch",
        "dependencies": [],
        "payload": {"violation": {"id": "INV_TRUTH_SCHEMA"}},
    }
    (workdir / "backlog" / "items" / "x.json").write_text(json.dumps(item, sort_keys=True, indent=2) + "\n", encoding="utf-8")

    created = propose_for_all_auto_patch_items(workdir=workdir, truth_hash_value=th)
    assert created, "expected at least one patch proposal"

    patch = json.loads(created[0].read_text(encoding="utf-8"))
    assert patch["patch_kind"] == "schema"
    assert patch["migrations"]["actions"][0]["op"] == "ensure_schema_version"
