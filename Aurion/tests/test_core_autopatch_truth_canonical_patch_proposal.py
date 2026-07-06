from __future__ import annotations

import json
from pathlib import Path


def test_autopatch_proposes_truth_canonical_patch(tmp_path: Path) -> None:
    """Backlog items for canonical truth violations should yield a deterministic truth patch proposal."""

    workdir = tmp_path / "workdir"
    (workdir / "ops").mkdir(parents=True, exist_ok=True)
    (workdir / "backlog" / "items").mkdir(parents=True, exist_ok=True)
    (workdir / "patch_queue" / "proposed").mkdir(parents=True, exist_ok=True)

    # Put a non-canonical commands.jsonl in truth
    (workdir / "commands.jsonl").write_text('{"b":2,"a":1}\n', encoding="utf-8")

    # Create required world.json (for truth_hash and invariant runner compatibility)
    (workdir / "world.json").write_text('{"schema":"world_v1","schema_version":1,"tick":0,"seed":1}\n', encoding="utf-8")

    # Backlog item shaped like backlog_engine output for invariant violations
    item = {
        "schema": "backlog_item_v1",
        "id": "BL_INV_TRUTH_JSONL_CANONICAL_TEST",
        "severity": "HARD",
        "scope": "truth",
        "trigger": "INV_TRUTH_JSONL_CANONICAL",
        "message": "non_canonical_jsonl_lines",
        "acceptance_tests": ["tools/invariant_runner.py"],
        "auto_plan": "auto_truth_canonical_patch",
        "dependencies": [],
        "payload": {
            "report": "ops/invariant_report.json",
            "violation": {
                "id": "INV_TRUTH_JSONL_CANONICAL",
                "reason": "non_canonical_jsonl_lines",
                "details": ["commands.jsonl:1:non_canonical"],
            },
        },
    }
    item_path = workdir / "backlog" / "items" / "item.json"
    item_path.write_text(json.dumps(item, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    from aurion_core.truth import truth_hash
    from aurion_core.autopatch import propose_for_all_auto_patch_items

    th = truth_hash(workdir)
    created = propose_for_all_auto_patch_items(workdir=workdir, truth_hash_value=th)
    assert created, "expected a patch proposal"

    patch = json.loads(created[0].read_text(encoding="utf-8"))
    assert patch.get("patch_kind") == "feature"
    ops = patch.get("operations") or []
    assert any(op.get("path") == "commands.jsonl" for op in ops)
