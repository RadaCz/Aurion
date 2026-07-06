from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List


def _read_json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def check_beta_health(workdir: str) -> Dict[str, Any]:
    """Beta health gate (offline, deterministic).

    This gate is intentionally file-based: it validates that the workdir
    contains minimum truth artifacts and that they are schema-valid.
    """
    wd = Path(workdir)
    # Map may be either explicit map.json (older builds) or derived via world_meta.json (current).
    required = ["world.json", "players.json", "villages.json"]
    missing: List[str] = []
    for fn in required:
        if not (wd / fn).exists():
            missing.append(fn)

    # map artifact requirement: map.json OR world_meta.json
    if not (wd / "map.json").exists() and not (wd / "world_meta.json").exists():
        missing.append("map.json|world_meta.json")

    if missing:
        return {"ok": False, "code": "missing_truth_files", "missing": sorted(missing)}

    # Schema validation (truth must be valid)
    from aurion_core.schema_registry import validate_doc

    for fn in required:
        doc = _read_json(wd / fn)
        validate_doc(fn, doc)

    if (wd / "map.json").exists():
        doc = _read_json(wd / "map.json")
        validate_doc("map.json", doc)
    elif (wd / "world_meta.json").exists():
        doc = _read_json(wd / "world_meta.json")
        validate_doc("world_meta.json", doc)

    return {"ok": True, "code": "ok", "required": required + ["map.json|world_meta.json"]}
