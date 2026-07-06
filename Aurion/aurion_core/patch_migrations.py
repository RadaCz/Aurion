"""Deterministic, sandboxed migration helpers for schema patches.

This module is intentionally conservative:

- It only operates on files that are part of TruthContract.v1().
- It only supports a small allowlist of actions.
- It never touches ops/ or ui_cache/.

The purpose is to make schema patches structurally complete (migration + tests)
without enabling arbitrary code execution.

Migration spec (PatchSpec.v1 field: `migrations`) supports:

{
  "from": 1,
  "to": 1,
  "actions": [
    {"op": "ensure_schema_version", "files": ["players.json", ...]},
    {"op": "set_schema_version", "map": {"players.json": 1}},
    {"op": "set_top_key", "file": "ruleset.json", "key": "schema", "value": "ruleset_v1"}
  ]
}

All actions are deterministic and only mutate the staging truth sandbox.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List

from .canonical_json import canonical_dumps
from .truth import TruthContract
from .schema_registry import ensure_schema_version


class MigrationError(ValueError):
    pass


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, obj: Any) -> None:
    # Canonical truth bytes MUST be stable and must match INV_TRUTH_CANONICAL_JSON
    # (canonical JSON + trailing LF newline). Use atomic replace to avoid partial writes.
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(canonical_dumps(obj) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def apply_migrations(staging_workdir: Path, migrations: Dict[str, Any]) -> None:
    """Apply a conservative migration plan to a staging truth sandbox."""
    if not isinstance(migrations, dict):
        raise MigrationError("migrations must be an object")

    actions = migrations.get("actions", [])
    if actions is None:
        actions = []
    if not isinstance(actions, list):
        raise MigrationError("migrations.actions must be a list")

    tc = TruthContract.v1()
    allowed_files = set(tc.truth_files)

    for a in actions:
        if not isinstance(a, dict):
            raise MigrationError("migration action must be object")
        op = a.get("op")
        if op == "ensure_schema_version":
            files = a.get("files", [])
            if not isinstance(files, list):
                raise MigrationError("ensure_schema_version.files must be list")
            for rel in files:
                if not isinstance(rel, str) or rel not in allowed_files:
                    raise MigrationError(f"file not allowed: {rel}")
                p = staging_workdir / rel
                if not p.exists():
                    continue
                doc = _read_json(p)
                doc = ensure_schema_version(rel, doc)
                _write_json(p, doc)

        elif op == "set_schema_version":
            m = a.get("map", {})
            if not isinstance(m, dict):
                raise MigrationError("set_schema_version.map must be object")
            for rel, ver in m.items():
                if not isinstance(rel, str) or rel not in allowed_files:
                    raise MigrationError(f"file not allowed: {rel}")
                if not isinstance(ver, int):
                    raise MigrationError("schema version must be int")
                p = staging_workdir / rel
                if not p.exists():
                    continue
                doc = _read_json(p)
                if isinstance(doc, dict):
                    doc = dict(doc)
                    doc["schema_version"] = ver
                    _write_json(p, doc)

        elif op == "set_top_key":
            rel = a.get("file")
            key = a.get("key")
            if not isinstance(rel, str) or rel not in allowed_files:
                raise MigrationError(f"file not allowed: {rel}")
            if not isinstance(key, str) or not key:
                raise MigrationError("set_top_key.key must be non-empty")
            p = staging_workdir / rel
            if not p.exists():
                continue
            doc = _read_json(p)
            if not isinstance(doc, dict):
                raise MigrationError(f"{rel} must be object")
            doc = dict(doc)
            doc[key] = a.get("value")
            _write_json(p, doc)

        else:
            raise MigrationError(f"unsupported migration op: {op}")
