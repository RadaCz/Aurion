from __future__ import annotations

import json
from pathlib import Path


def test_patch_migration_ensure_schema_version(tmp_path: Path) -> None:
    # Staging truth sandbox
    wd = tmp_path / "wd"
    wd.mkdir()

    # players.json without schema_version
    (wd / "players.json").write_text(json.dumps({"schema": "players_v1", "players": {}}), encoding="utf-8")

    from aurion_core.patch_migrations import apply_migrations
    apply_migrations(wd, {"from": 1, "to": 1, "actions": [{"op": "ensure_schema_version", "files": ["players.json"]}]})

    doc = json.loads((wd / "players.json").read_text(encoding="utf-8"))
    assert doc.get("schema_version") == 1


def test_patch_migration_set_top_key(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    wd.mkdir()
    (wd / "ruleset.json").write_text(json.dumps({"schema_version": 1, "schema": "ruleset_v1"}), encoding="utf-8")

    from aurion_core.patch_migrations import apply_migrations
    apply_migrations(wd, {"from": 1, "to": 1, "actions": [{"op": "set_top_key", "file": "ruleset.json", "key": "schema", "value": "ruleset_v1"}]})

    doc = json.loads((wd / "ruleset.json").read_text(encoding="utf-8"))
    assert doc["schema"] == "ruleset_v1"
