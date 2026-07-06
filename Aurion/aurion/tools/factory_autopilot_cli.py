"""aurion.tools.factory_autopilot_cli

Deterministic "Factory" bridge for Aurion_RELEASE_V98_DEBT_FREE.

Purpose
-------
The legacy "Preaurion" branch contains a richer *Factory / WorkItem → Contract* pipeline,
but it is not safe to import directly because it uses nondeterministic primitives
(uuid, datetime.now, etc.).

This module ports only the *useful* part in a deterministic way:

    WorkItem(JSON) -> aurion_core Contract(JSON) -> aurion_core runtime verdict

It intentionally does NOT execute arbitrary shell commands.
It relies on the existing aurion_core extension mechanism:
 - validators: "noop", "file_exists:<rel>", "no_timestamps:<scope>"
 - criteria:   "always", "file_exists:<rel>"

CLI
---
    python -m aurion.tools.factory_autopilot_cli <work_item.json> <workdir>

It writes:
    <workdir>/.aurion/contract.generated.json

and prints the verdict string returned by aurion_core.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

from aurion.tools.test_profile_runner import run_profiles


def _canonical_json_bytes(obj: Any) -> bytes:
    # Deterministic serialization.
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _sha256_hex(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _read_json(path: Path) -> Dict[str, Any]:
    raw = path.read_text(encoding="utf-8")
    obj = json.loads(raw)
    if not isinstance(obj, dict):
        raise ValueError("work_item must be a JSON object")
    return obj


def _as_str_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list) and all(isinstance(x, str) for x in value):
        return list(value)
    raise ValueError("expected list[str]")


def _extract_file_exists_tokens(lines: List[str]) -> List[str]:
    out: List[str] = []
    for s in lines:
        if isinstance(s, str) and s.startswith("file_exists:"):
            out.append(s)
    return out


def build_contract_from_work_item(work_item: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """Return (contract_dict, dropped_notes).

    The base aurion_core contract format is simple. We keep the user text in notes.
    """
    goal = work_item.get("goal")
    if not isinstance(goal, str) or not goal.strip():
        raise ValueError("work_item.goal must be non-empty string")

    scope = work_item.get("scope")
    scope_list = _as_str_list(scope)

    success_criteria_in = _as_str_list(work_item.get("success_criteria"))
    constraints = work_item.get("constraints")
    if constraints is None:
        constraints = {}
    if not isinstance(constraints, dict):
        raise ValueError("work_item.constraints must be object")

    max_iterations = work_item.get("max_iterations")
    if max_iterations is None:
        max_iterations_int = 1
    elif isinstance(max_iterations, int) and not isinstance(max_iterations, bool) and max_iterations > 0:
        max_iterations_int = int(max_iterations)
    else:
        raise ValueError("work_item.max_iterations must be positive int")

    time_budget_sec = constraints.get("time_budget_sec")
    if time_budget_sec is None:
        time_budget_int = 600
    elif isinstance(time_budget_sec, int) and not isinstance(time_budget_sec, bool) and time_budget_sec > 0:
        time_budget_int = int(time_budget_sec)
    else:
        raise ValueError("constraints.time_budget_sec must be positive int")

    forbidden_actions = _as_str_list(constraints.get("forbidden"))

    required_tests = _as_str_list(work_item.get("required_tests"))
    if len(required_tests) == 0:
        # Deterministic default mapping when the WorkItem does not pin required_tests.
        # Rule: smoke=True -> core_smoke
        # Else by risk_level: LOW -> core_smoke, MEDIUM -> core_full, HIGH -> core_full
        smoke = work_item.get("smoke")
        if isinstance(smoke, bool) and smoke is True:
            required_tests = ["core_smoke"]
        else:
            risk = work_item.get("risk_level")
            risk_s = risk.strip().upper() if isinstance(risk, str) else "LOW"
            if risk_s == "MEDIUM":
                required_tests = ["core_full"]
            elif risk_s == "HIGH":
                required_tests = ["core_full"]
            else:
                required_tests = ["core_smoke"]

    # Deterministic contract_id derived from canonical work item content.
    wi_hash = _sha256_hex(_canonical_json_bytes(work_item))
    contract_id = f"factory_{wi_hash[:16]}"

    # Invariants in this release are limited; always enforce workdir exists.
    invariants: List[str] = ["workdir_exists"]

    # Validators & criteria supported via aurion.runner dynamic registry.
    validation_set: List[str] = ["noop"]
    criteria: List[str] = ["always"]

    # Allow WorkItem to request deterministic hygiene checks.
    if constraints.get("no_nondeterminism") is True:
        # checks JSON files in workdir or sub-scope for created_at/updated_at
        validation_set.append("no_timestamps:workdir")

    # Promote explicit file existence expectations into both validators and criteria.
    file_tokens = _extract_file_exists_tokens(success_criteria_in)
    for t in file_tokens:
        validation_set.append(t)
        criteria.append(t)

    # Anything we cannot map into executable criteria becomes a note.
    dropped_notes = [s for s in success_criteria_in if not (isinstance(s, str) and s.startswith("file_exists:"))]

    contract: Dict[str, Any] = {
        "contract_id": contract_id,
        "goal": goal,
        "invariants": invariants,
        "success_criteria": criteria,
        "validation_set": validation_set,
        "forbidden_actions": forbidden_actions,
        "limits": {"max_iterations": max_iterations_int, "time_budget_sec": time_budget_int},
        "required_tests": required_tests,
        # Non-core metadata (allowed; aurion_core ignores extra keys)
        "notes": {
            "scope": scope_list,
            "success_criteria_text": dropped_notes,
            "source": "factory_autopilot_cli",
            "work_item_hash": wi_hash,
            "baseline_ref": work_item.get("baseline_ref"),
        },
    }
    return contract, dropped_notes


def write_generated_contract(workdir: Path, contract: Dict[str, Any]) -> Path:
    out_dir = workdir / ".aurion"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "contract.generated.json"
    out_path.write_text(json.dumps(contract, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    return out_path


def main(argv: List[str]) -> int:
    if len(argv) != 3:
        print("Usage: python -m aurion.tools.factory_autopilot_cli <work_item.json> <workdir>")
        return 2

    work_item_path = Path(argv[1]).resolve()
    workdir = Path(argv[2]).resolve()
    if not work_item_path.exists():
        print(f"work_item not found: {work_item_path}")
        return 2
    workdir.mkdir(parents=True, exist_ok=True)

    work_item = _read_json(work_item_path)
    contract, _ = build_contract_from_work_item(work_item)
    contract_path = write_generated_contract(workdir, contract)

    # Run required test profiles (ops scope) before allowing core run.
    required = contract.get("required_tests")
    if isinstance(required, list) and all(isinstance(x, str) for x in required):
        repo_root = Path(__file__).resolve().parents[2]
        ok, _results = run_profiles(repo_root=repo_root, profile_names=list(required))
        if not ok:
            print("TEST_FAIL")
            return 1

    # Run via aurion.runner so dynamic prefixes (file_exists:, no_timestamps:) are registered.
    from aurion.runner import run_contract

    verdict = run_contract(str(contract_path), str(workdir), load_defaults=True)
    print(verdict)
    # Keep exit code simple: FREEZE -> 0 else 1
    return 0 if str(verdict).strip().upper() == "FREEZE" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
