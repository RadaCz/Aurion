from __future__ import annotations

import json
from pathlib import Path

from aurion_core.autopatch import propose_for_all_auto_patch_items


def test_autopatch_generates_test_plan_patch(tmp_path: Path) -> None:
    workdir = tmp_path / "workdir"
    items_dir = workdir / "backlog" / "items"
    items_dir.mkdir(parents=True)

    item = {
        "schema": "backlog_item_v1",
        "id": "BL_SOFT_X",
        "severity": "SOFT",
        "scope": "game",
        "trigger": "INV_SOFT_TEST",
        "message": "soft warning",
        "acceptance_tests": ["tests/test_something.py"],
        "auto_plan": "auto_test_patch",
        "dependencies": [],
        "payload": {"x": 1},
    }
    (items_dir / "BL_SOFT_X.json").write_text(json.dumps(item, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    created = propose_for_all_auto_patch_items(workdir=workdir, truth_hash_value="deadbeef")
    assert created, "expected at least one proposed patch"

    patch_path = created[0]
    patch = json.loads(patch_path.read_text(encoding="utf-8"))
    assert patch["patch_kind"] == "ops"
    assert patch["patch_id"].endswith("_TESTS")
    assert patch["ops"][0]["op"] == "write_json"
    assert patch["ops"][0]["path"].startswith("ops/test_proposals/")
