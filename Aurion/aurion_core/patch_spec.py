from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps

PATCH_KINDS = ("schema", "balance", "feature", "ops", "ui", "tests")


@dataclass(frozen=True)
class PatchSpec:
    patch_id: str
    patch_kind: str
    input_truth_hash: str
    expected_truth_hash: Optional[str]
    expected_invariants: List[str]
    rollback: Dict[str, Any]
    meta: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": "patch_spec_v1",
            "patch_id": self.patch_id,
            "patch_kind": self.patch_kind,
            "input_truth_hash": self.input_truth_hash,
            "expected_truth_hash": self.expected_truth_hash,
            "expected_invariants": self.expected_invariants,
            "rollback": self.rollback,
            "meta": self.meta,
        }


def write_patch_spec(path: Path, spec: PatchSpec) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_dumps(spec.to_dict()) + "\n", encoding="utf-8")



def validate_patch_dict(patch: Dict[str, Any]) -> None:
    """Validate PatchSpec dict (schema patch governance).

    This function enforces minimum required fields and additional rules for
    schema patches:
      - schema patches MUST declare migrations and acceptance_tests
    """
    if not isinstance(patch, dict):
        raise ValueError("patch must be dict")

    patch_id = patch.get("patch_id")
    if not isinstance(patch_id, str) or not patch_id.strip():
        raise ValueError("patch_id is required")

    patch_kind = patch.get("patch_kind")
    if patch_kind not in PATCH_KINDS:
        raise ValueError(f"patch_kind must be one of {PATCH_KINDS}")

    # truth hash fields are allowed to be empty for ops/ui/tests patches,
    # but for truth-affecting patches it must be present.
    if patch_kind in ("schema", "balance", "feature"):
        ith = patch.get("input_truth_hash")
        if not isinstance(ith, str) or not ith.strip():
            raise ValueError("input_truth_hash is required for truth patches")

    rollback = patch.get("rollback")
    if rollback is None:
        # allow legacy specs without rollback by providing empty
        patch["rollback"] = {}
    elif not isinstance(rollback, dict):
        raise ValueError("rollback must be dict")

    exp_inv = patch.get("expected_invariants", [])
    if exp_inv is None:
        exp_inv = []
        patch["expected_invariants"] = exp_inv
    if not isinstance(exp_inv, list) or any(not isinstance(x, str) for x in exp_inv):
        raise ValueError("expected_invariants must be list[str]")

    # For schema patches, migrations + acceptance_tests are mandatory.
    if patch_kind == "schema":
        mig = patch.get("migrations")
        if not isinstance(mig, dict) or not mig:
            raise ValueError("schema patch requires non-empty migrations dict")
        # minimal shape: {"from": int, "to": int, "steps": [...]}
        if "from" not in mig or "to" not in mig:
            raise ValueError("migrations must include 'from' and 'to'")
        at = patch.get("acceptance_tests")
        if not isinstance(at, list) or not at or any(not isinstance(x, str) for x in at):
            raise ValueError("schema patch requires acceptance_tests: non-empty list[str]")
