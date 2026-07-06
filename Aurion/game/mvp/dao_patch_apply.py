from __future__ import annotations

"""DAO patch-only apply (SSOT).

Governance must mutate world state only through an explicit patch document.
The patch document is the single input that drives the mutation.

Runtime storage:
  <workdir>/patches/<patch_id>.json

The patches/ directory is intentionally outside TruthContract.v1 truth hash.
It exists for replay/audit (ops), not as part of truth itself.
"""

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps


def det_patch_id(*, seed: int, tick: int, proposal_id: str, kind: str) -> str:
    material = f"dao_patch:{seed}:{tick}:{proposal_id}:{kind}".encode("utf-8")
    return "PATCH_DAO_" + hashlib.sha256(material).hexdigest()[:12]


def build_patch_from_proposal(
    *,
    seed: int,
    tick: int,
    proposal_id: str,
    proposal_type: str,
    payload: Dict[str, Any],
    vote_snapshot: Dict[str, Any],
) -> Dict[str, Any]:
    ptype = str(proposal_type or "")
    if not ptype:
        raise ValueError("proposal_type missing")

    ops: List[Dict[str, Any]] = []
    kind = "feature"

    if ptype == "CHANGE_RULESET":
        rs = str(payload.get("ruleset_id") or "")
        if not rs:
            raise ValueError("CHANGE_RULESET missing ruleset_id")
        kind = "balance"
        ops.append({"op": "set_world", "path": "epoch_ruleset_id", "value": rs})

    elif ptype == "PATCH_RULESET":
        diff = payload.get("diff")
        if not isinstance(diff, dict):
            raise ValueError("PATCH_RULESET invalid diff")
        kind = "balance"
        ops.append({"op": "set_world", "path": "ruleset_patch", "value": diff})

    elif ptype == "END_SEASON":
        kind = "feature"
        ops.append({"op": "set_world", "path": "season_end_requested", "value": True})

    elif ptype == "START_NEW_EPOCH":
        kind = "feature"
        rs = payload.get("ruleset_id")
        rs_value = str(rs) if rs is not None else ""
        ops.append({"op": "epoch_increment", "ruleset_id": rs_value})

    else:
        raise ValueError(f"Unhandled proposal type: {ptype}")

    patch_id = det_patch_id(seed=seed, tick=tick, proposal_id=str(proposal_id), kind=kind)
    return {
        "schema": "dao_patch_v1",
        "patch_id": patch_id,
        "kind": kind,
        "proposal_id": str(proposal_id),
        "proposal_type": ptype,
        "created_tick": int(tick),
        "vote_snapshot": dict(vote_snapshot or {}),
        "operations": ops,
    }


def apply_dao_patch(*, world: Dict[str, Any], patch: Dict[str, Any]) -> None:
    if not isinstance(patch, dict):
        raise ValueError("patch must be object")
    if str(patch.get("schema") or "") != "dao_patch_v1":
        raise ValueError("invalid patch schema")

    ops = patch.get("operations")
    if not isinstance(ops, list):
        raise ValueError("patch.operations must be list")

    for op in ops:
        if not isinstance(op, dict):
            raise ValueError("patch op must be object")
        kind = str(op.get("op") or "")

        if kind == "set_world":
            key = str(op.get("path") or "")
            if key not in {"epoch_ruleset_id", "ruleset_patch", "season_end_requested"}:
                raise ValueError(f"set_world path not allowed: {key}")
            world[key] = op.get("value")
            continue

        if kind == "epoch_increment":
            cur = int(world.get("epoch_id", 1) or 1)
            world["epoch_id"] = cur + 1
            season = world.setdefault("season", {})
            if not isinstance(season, dict):
                season = {}
                world["season"] = season
            season["start_tick"] = int(world.get("tick", 0) or 0)
            rs = str(op.get("ruleset_id") or "")
            if rs:
                world["epoch_ruleset_id"] = rs
            continue

        raise ValueError(f"patch op not allowed: {kind}")


def write_patch(*, workdir: str, patch: Dict[str, Any]) -> str:
    wd = Path(workdir)
    patches_dir = wd / "patches"
    patches_dir.mkdir(parents=True, exist_ok=True)
    patch_id = str(patch.get("patch_id") or "")
    if not patch_id:
        raise ValueError("patch_id missing")
    out = patches_dir / f"{patch_id}.json"
    out.write_text(canonical_dumps(patch) + "\n", encoding="utf-8")
    return out.relative_to(wd).as_posix()


def read_patch(*, workdir: str, patch_id: str) -> Dict[str, Any]:
    wd = Path(workdir)
    p = (wd / "patches" / f"{patch_id}.json").resolve()
    if not p.exists():
        raise FileNotFoundError(f"patch not found: {patch_id}")
    obj = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("patch must be object")
    return obj
