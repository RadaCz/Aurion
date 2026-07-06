"""Artifact binding V1 (A1.1 authority hardening).

Computes the exact identity of the deliverable artifacts of an agent order at
a point in time:

  - run_id                    latest run for the order
  - contract_sha256           sha256 of agent/<oid>/agent_contract.json bytes
  - outputs_manifest_sha256   sha256 of the canonical [{path, sha256}] list
                              over agent/<oid>/outputs/* (sorted paths)

A human approval stores this binding; delivery is only allowed while the
binding still matches the latest run and the artifacts on disk. Any new run,
intake change, contract change or output change therefore invalidates the
approval automatically.
"""

from __future__ import annotations

import hashlib
import os
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            while True:
                b = f.read(1024 * 1024)
                if not b:
                    break
                h.update(b)
    except OSError:
        return ""
    return h.hexdigest()


def contract_sha256(workdir: str, order_id: str) -> str:
    p = os.path.join(workdir, "agent", str(order_id), "agent_contract.json")
    return _sha256_file(p) if os.path.isfile(p) else ""


def outputs_manifest_sha256(workdir: str, order_id: str) -> str:
    """Deterministic hash of the outputs directory content (paths + bytes)."""
    outputs_dir = os.path.join(workdir, "agent", str(order_id), "outputs")
    items = []
    if os.path.isdir(outputs_dir):
        for root, dirs, files in os.walk(outputs_dir):
            dirs.sort()
            for fn in sorted(files):
                p = os.path.join(root, fn)
                rel = os.path.relpath(p, outputs_dir).replace("\\", "/")
                items.append({"path": rel, "sha256": _sha256_file(p)})
    items.sort(key=lambda it: it["path"])
    return hashlib.sha256(canonical_dumps(items).encode("utf-8")).hexdigest()


def compute_artifact_binding(workdir: str, order_id: str) -> Dict[str, Any]:
    """Binding of the CURRENT artifacts of an order. Read-only."""
    from studio.monitoring.agent_run_log_v1 import latest_run_record

    latest = latest_run_record(workdir, str(order_id))
    return {
        "run_id": str((latest or {}).get("run_id") or ""),
        "contract_sha256": contract_sha256(workdir, order_id),
        "outputs_manifest_sha256": outputs_manifest_sha256(workdir, order_id),
    }


def binding_matches(approval: Dict[str, Any], current: Dict[str, Any]) -> bool:
    """True when an approval's stored binding exactly matches the current one."""
    if not isinstance(approval, dict) or not isinstance(current, dict):
        return False
    for k in ("run_id", "contract_sha256", "outputs_manifest_sha256"):
        a = str(approval.get(k) or "")
        c = str(current.get(k) or "")
        if not a or not c or a != c:
            return False
    return True
