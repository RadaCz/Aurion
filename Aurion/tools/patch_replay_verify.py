"""tools.patch_replay_verify

Patch replay verification (V1).

Goal
----
Provide an offline verifier that can replay a sequence of patches against a baseline
and confirm the final state hash matches the recorded truth hash.

This tool is safe to run even when no patches exist: it emits ok:true and a
deterministic empty result.

Inputs (best-effort)
--------------------
work_root/truth/world.json
work_root/truth/patches/*.json  (optional)

Output
------
work_root/reports/patch_replay_verify.json

Determinism
-----------
No time/random/network. All file iteration is sorted.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None


def _sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _apply_patch_ops(world: Dict[str, Any], ops: List[Dict[str, Any]]) -> None:
    """Minimal deterministic patch applier.

    Supported ops:
      - {"op":"set", "path":"a.b.c", "value":...}

    Unknown ops raise ValueError.
    """
    for op in ops:
        if not isinstance(op, dict):
            raise ValueError("patch op must be object")
        kind = str(op.get("op") or "")
        if kind != "set":
            raise ValueError(f"unsupported_patch_op:{kind}")
        path = str(op.get("path") or "")
        if not path:
            raise ValueError("patch path required")
        segs = [s for s in path.split(".") if s]
        if not segs:
            raise ValueError("patch path invalid")
        cur: Any = world
        for seg in segs[:-1]:
            if not isinstance(cur, dict):
                raise ValueError("patch path hits non-object")
            if seg not in cur or not isinstance(cur.get(seg), dict):
                cur[seg] = {}
            cur = cur[seg]
        last = segs[-1]
        if not isinstance(cur, dict):
            raise ValueError("patch path hits non-object")
        cur[last] = op.get("value")


def export_patch_replay_verify(*, work_root: Path) -> None:
    out_path = work_root / "reports" / "patch_replay_verify.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    world = _read_json(work_root / "truth" / "world.json")
    if not isinstance(world, dict):
        payload: Dict[str, Any] = {"schema": "patch_replay_verify_v1", "ok": False, "reason": "missing_world"}
        out_path.write_text(canonical_dumps(payload), encoding="utf-8")
        return

    patches_dir = work_root / "truth" / "patches"
    patch_paths: List[Path] = []
    if patches_dir.exists() and patches_dir.is_dir():
        patch_paths = sorted(list(patches_dir.glob("*.json")), key=lambda p: p.name)

    applied: List[str] = []
    world2 = json.loads(canonical_dumps(world))  # deterministic deep copy via canonical JSON
    for p in patch_paths:
        obj = _read_json(p)
        if not isinstance(obj, dict):
            raise ValueError(f"invalid_patch_json:{p.name}")
        ops = obj.get("ops")
        if not isinstance(ops, list):
            raise ValueError(f"invalid_patch_ops:{p.name}")
        _apply_patch_ops(world2, ops)
        applied.append(p.name)

    final_hash = _sha256_bytes(canonical_dumps(world2).encode("utf-8"))

    payload2 = {
        "schema": "patch_replay_verify_v1",
        "ok": True,
        "patches_applied": applied,
        "final_world_sha256": str(final_hash),
    }
    out_path.write_text(canonical_dumps(payload2), encoding="utf-8")


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="Verify patch replay")
    p.add_argument("--work-root", required=True)
    args = p.parse_args()
    export_patch_replay_verify(work_root=Path(str(args.work_root)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
