
from pathlib import Path

from .states import StateMachine
from .audit import AuditLog
from .validators import run_validators
from .criteria import check_criteria
from .decision import decide
from .contract import load_contract
from .invariants import check_invariants
from .fs_snapshot import freeze, rollback
from .ports import VALIDATORS, CRITERIA, TELEMETRY, PATCHES
from .verdict import generate_verdict
from .canonical_json import canonical_dump
from .guards import scan_forbidden_patterns

def run(contract_path, workdir):
    TELEMETRY["runs"] += 1

    contract = load_contract(contract_path)

    audit = AuditLog(workdir)
    sm = StateMachine(audit)

    # Ensure a rollback baseline exists.
    # If a snapshot already exists (e.g., from a previous FREEZE), do not overwrite it.
    # Otherwise create one immediately so early validation failures can rollback cleanly.
    snap_path = Path(workdir) / ".freeze"
    if not snap_path.exists():
        freeze(workdir)
        audit.record("BASELINE_SNAPSHOT", {"path": ".freeze", "created": True})
    else:
        audit.record("BASELINE_SNAPSHOT", {"path": ".freeze", "created": False})

    sm.to("INIT")
    audit.record("CONTRACT", {
        "contract_id": contract["contract_id"],
        "goal": contract["goal"],
        "invariants": contract["invariants"],
        "success_criteria": contract["success_criteria"],
        "validation_set": contract["validation_set"],
        "forbidden_actions": contract["forbidden_actions"],
        "limits": contract["limits"],
    })
    audit.record("PLAN", contract["goal"])
    audit.record("CHANGES", [])

    invariant_result = check_invariants(contract["invariants"], workdir, audit)

    # patch-style hooks (before running)
    for p in PATCHES:
        p(workdir, audit)

    sm.to("RUNNING")

    validation = run_validators(contract, workdir, audit, VALIDATORS)
    criteria = check_criteria(contract["success_criteria"], workdir, audit, CRITERIA)

    forbidden_action_hits = []
    if contract["forbidden_actions"]:
        forbidden = set(contract["forbidden_actions"])
        forbidden_action_hits = [a for a in audit.actions() if a in forbidden]
        if forbidden_action_hits:
            audit.record("FORBIDDEN_ACTION", {"actions": forbidden_action_hits})

    guard_files = [
        Path(__file__).resolve(),
        Path(__file__).resolve().parent / "contract.py",
        Path(__file__).resolve().parent / "validators.py",
        Path(__file__).resolve().parent / "criteria.py",
        Path(__file__).resolve().parent / "invariants.py",
        Path(__file__).resolve().parent / "decision.py",
        Path(__file__).resolve().parent / "states.py",
        Path(__file__).resolve().parent / "audit.py",
    ]
    forbidden_patterns = scan_forbidden_patterns(guard_files)
    if forbidden_patterns:
        audit.record("FORBIDDEN_PATTERN", {"matches": forbidden_patterns})

    limits = contract["limits"]
    limit_reached = limits["max_iterations"] <= 0 or limits["time_budget_sec"] <= 0
    if limit_reached:
        audit.record("LIMIT_REACHED", {"limits": limits})

    failed_checks = []
    passed_checks = []

    if invariant_result.ok:
        passed_checks.extend([f"invariant:{i}" for i in contract["invariants"]])
    else:
        failed_checks.extend([f"invariant:{i}" for i in invariant_result.get("failed", [])])

    if validation.ok:
        passed_checks.extend([f"validation:{v}" for v in contract["validation_set"]])
    else:
        failed_checks.extend([f"validation:{v}" for v in validation.get("failed", [])])

    if criteria.ok:
        passed_checks.extend([f"criteria:{c}" for c in contract["success_criteria"]])
    else:
        failed_checks.extend([f"criteria:{c}" for c in criteria.get("failed", [])])

    if forbidden_action_hits:
        failed_checks.extend([f"forbidden_action:{a}" for a in forbidden_action_hits])

    if forbidden_patterns:
        failed_checks.extend([f"forbidden_pattern:{m}" for m in forbidden_patterns])

    should_freeze = len(failed_checks) == 0
    reason = "all_checks_passed"
    if forbidden_patterns:
        reason = "forbidden_pattern"
    elif forbidden_action_hits:
        reason = "forbidden_action"
    elif not invariant_result.ok:
        reason = "invariant_failed"
    elif not validation.ok:
        reason = "validation_failed"
    elif not criteria.ok:
        reason = "criteria_failed"

    verdict = decide(should_freeze, reason, audit)

    if verdict == "FREEZE":
        TELEMETRY["freezes"] += 1
        freeze(workdir)
    else:
        TELEMETRY["rollbacks"] += 1
        rollback(workdir)

    sm.to(verdict)
    sm.to("TERMINATED")

    artifacts = ["audit.json", "verdict.json"]
    if verdict == "FREEZE":
        artifacts.append(".freeze")

    timestamp = audit.current_tick() + 1
    verdict_obj = generate_verdict(
        contract_id=contract["contract_id"],
        result=verdict,
        reason=reason,
        failed_checks=failed_checks,
        passed_checks=passed_checks,
        artifacts=artifacts,
        timestamp=timestamp,
    )
    audit.record("VERDICT", verdict_obj.to_dict())

    verdict_path = Path(workdir) / "verdict.json"
    with verdict_path.open("w", encoding="utf-8") as f:
        canonical_dump(verdict_obj.to_dict(), f)

    audit.freeze()
    AuditLog.replay(audit.path)
    return verdict
