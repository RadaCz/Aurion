"""
AURION FACTORY SELF-IMPROVEMENT LOOP v1.0

Gated, deterministic self-improvement: factory generates follow-up work items
after FREEZE/ROLLBACK, but only when guards pass (no spam, core-locked).
"""
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Any, Optional

from aurion.work.work_item import WorkItem, WorkItemSource, WorkItemStatus

logger = logging.getLogger(__name__)

# Core locked paths (must not be touched)
CORE_LOCKED_PATHS = {
    "aurion/core/",
    "dist/aurion_core_dist/aurion/core/",
    "aurion/core/aurion_core.py",
    "aurion/core/audit_format.py",
    "aurion/core/contract_format.py",
    "aurion/core/enforcement.py"
}


def load_self_improve_history(work_root: Path) -> Dict[str, Any]:
    """Načíst self-improve history"""
    history_file = work_root / ".self_improve_history.json"
    if history_file.exists():
        try:
            with open(history_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Failed to load self-improve history: {e}")
            return {}
    return {}


def save_self_improve_history(work_root: Path, history: Dict[str, Any]) -> None:
    """Uložit self-improve history"""
    history_file = work_root / ".self_improve_history.json"
    history_file.parent.mkdir(parents=True, exist_ok=True)
    with open(history_file, 'w', encoding='utf-8') as f:
        json.dump(history, f, indent=2)


def check_core_locked(scope: List[str]) -> bool:
    """Zkontrolovat, zda scope sahá do core locked paths"""
    for scope_item in scope:
        for locked_path in CORE_LOCKED_PATHS:
            if locked_path in scope_item:
                return True
    return False


def derive_work_items_from_result(
    work_item: WorkItem,
    run_result: Dict[str, Any],
    audit_path: Optional[Path],
    legacy_inventory_path: Optional[Path] = None,
    max_chain_depth: int = 3
) -> List[WorkItem]:
    """
    Vygenerovat follow-up WorkItemy z výsledku
    
    Args:
        work_item: Původní WorkItem
        run_result: Výsledek z runner.run() (dict s verdict, iterations, final_decision)
        audit_path: Cesta k audit souboru
        legacy_inventory_path: Volitelná cesta k legacy inventory (pro kontext)
    
    Returns:
        List nových WorkItemů (0..K)
    """
    verdict = run_result.get("verdict")
    iterations = run_result.get("iterations", 0)
    final_decision = run_result.get("final_decision", {})
    
    generated = []
    
    # Guard: source == TEST → nikdy negeneruj
    if work_item.source == WorkItemSource.TEST:
        logger.debug(f"Skipping self-improvement for TEST source: {work_item.id}")
        return []
    
    # Guard: chain_depth limit
    metadata = work_item.constraints.get("_metadata", {})
    chain_depth = metadata.get("chain_depth", 0)
    if chain_depth >= max_chain_depth:
        logger.debug(f"Skipping self-improvement: chain_depth {chain_depth} >= {max_chain_depth}")
        return []
    
    # Guard: core-lock check
    if check_core_locked(work_item.scope):
        logger.debug(f"Skipping self-improvement: work_item touches core locked paths")
        return []
    
    if verdict == "FREEZE":
        # FREEZE → follow-up workitem
        # Deterministic: based on work_item goal + scope + audit evidence
        
        # Extract next step from goal/scope
        goal_parts = work_item.goal.lower().split()
        is_extraction = any(kw in goal_parts for kw in ["extract", "extraction", "extract"])
        is_integration = any(kw in goal_parts for kw in ["integrate", "integration", "integrate"])
        is_improvement = any(kw in goal_parts for kw in ["improve", "enhance", "harden", "strengthen"])
        
        # Determine follow-up goal
        if is_extraction:
            follow_goal = f"Expand extraction coverage for: {work_item.goal}"
            follow_scope = work_item.scope.copy()
            # Add adjacent areas if possible
            if len(follow_scope) > 0:
                # Keep same scope, but mark as expansion
                pass
        elif is_integration:
            follow_goal = f"Harden integration: {work_item.goal}"
            follow_scope = work_item.scope.copy()
        else:
            follow_goal = f"Next step: {work_item.goal}"
            follow_scope = work_item.scope.copy()
        
        # Create follow-up work item
        follow_metadata = {
            "parent_id": work_item.id,
            "chain_depth": chain_depth + 1,
            "reason": "FREEZE_FOLLOWUP",
            "parent_verdict": "FREEZE",
            "parent_iterations": iterations
        }
        
        # Copy constraints but add stricter validations
        follow_constraints = work_item.constraints.copy()
        if "real_validations" not in follow_constraints:
            follow_constraints["real_validations"] = []
        # Use argv-based passing to avoid Windows path escaping issues
        # Never embed path in string literal (backslashes cause escape sequences)
        follow_constraints["real_validations"].append({
            "id": "parent_audit_check",
            "command": f"python -c \"import sys; p=sys.argv[1]; f=open(p,'r',encoding='utf-8'); lines=f.readlines(); assert len(lines)>0, 'Audit empty'\" \"{audit_path}\"",
            "timeout": 10
        })
        
        follow_item = WorkItem(
            id=f"auto_{work_item.id}_followup",
            goal=follow_goal,
            scope=follow_scope,
            constraints=follow_constraints,
            success_criteria=[
                f"Follow-up to {work_item.id} completed",
                "All validations pass",
                "No regressions from parent work"
            ],
            max_iterations=work_item.max_iterations,
            priority=max(work_item.priority - 1, 1),  # Slightly lower priority
            source=WorkItemSource.FACTORY,
            status=WorkItemStatus.PENDING
        )
        
        # Add metadata to constraints (WorkItem doesn't have metadata field)
        follow_item.constraints["_metadata"] = follow_metadata
        
        generated.append(follow_item)
        
    elif verdict == "ROLLBACK":
        # ROLLBACK → triage workitem
        # Deterministic: analyze audit, propose safe fix
        
        reason = "Unknown reason"
        if isinstance(final_decision, dict):
            reason = final_decision.get("reasoning") or final_decision.get("justification", "Unknown reason")
        elif final_decision:
            reason = str(final_decision)
        
        # Create triage work item
        triage_goal = f"Triage and fix: {work_item.goal}"
        triage_scope = work_item.scope.copy()
        
        # Narrow scope if possible (deterministic heuristic)
        # Remove any paths that might be problematic
        safe_scope = []
        for scope_item in triage_scope:
            if not check_core_locked([scope_item]):
                safe_scope.append(scope_item)
        
        if not safe_scope:
            # If all scope is core-locked, skip
            logger.debug(f"Skipping triage: all scope is core-locked")
            return []
        
        triage_metadata = {
            "parent_id": work_item.id,
            "chain_depth": chain_depth + 1,
            "reason": "ROLLBACK_TRIAGE",
            "parent_verdict": "ROLLBACK",
            "parent_reason": reason,
            "parent_iterations": iterations
        }
        
        # Create triage constraints with additional safety
        triage_constraints = work_item.constraints.copy()
        triage_constraints["no_breaking_changes"] = True  # Always enforce
        
        # Add audit analysis validation
        # Use argv-based passing to avoid Windows path escaping issues
        # Never embed path in string literal (backslashes cause escape sequences)
        if audit_path:
            triage_constraints.setdefault("fast_validations", []).append({
                "id": "audit_analysis",
                "command": f"python -c \"import sys; p=sys.argv[1]; f=open(p,'r',encoding='utf-8'); lines=f.readlines(); assert len(lines)>0, 'Audit empty'\" \"{audit_path}\"",
                "timeout": 10
            })
        
        triage_item = WorkItem(
            id=f"auto_{work_item.id}_triage",
            goal=triage_goal,
            scope=safe_scope,
            constraints=triage_constraints,
            success_criteria=[
                f"Triage for {work_item.id} completed",
                "Root cause identified",
                "Safe fix proposed and validated",
                "No core changes"
            ],
            max_iterations=min(work_item.max_iterations, 3),  # Limit triage iterations
            priority=work_item.priority,  # Keep same priority for triage
            source=WorkItemSource.FACTORY,
            status=WorkItemStatus.PENDING
        )
        
        # Add metadata to constraints (WorkItem doesn't have metadata field)
        triage_item.constraints["_metadata"] = triage_metadata
        
        generated.append(triage_item)
    
    return generated


def gate_self_improvement(
    work_root: Path,
    max_backlog: int = 3,
    cooldown_hours: int = 6,
    max_chain_depth: int = 3
) -> tuple[bool, Optional[str]]:
    """
    Zkontrolovat guardy před self-improvement generováním
    
    Args:
        work_root: Work root directory
        max_backlog: Maximum items in backlog before blocking
        cooldown_hours: Hours between self-improvements
        max_chain_depth: Maximum chain depth (checked in derive_work_items_from_result)
    
    Returns:
        (can_proceed, reason_if_blocked)
    """
    work_root = Path(work_root)
    
    # Guard 1: in_progress musí být prázdný
    in_progress_dir = work_root / "in_progress"
    in_progress_files = list(in_progress_dir.glob("*.json")) if in_progress_dir.exists() else []
    if in_progress_files:
        return False, f"in_progress is not empty ({len(in_progress_files)} items)"
    
    # Guard 2: backlog musí být pod limitem
    backlog_dir = work_root / "backlog"
    backlog_files = list(backlog_dir.glob("*.json")) if backlog_dir.exists() else []
    # Exclude example files
    backlog_files = [f for f in backlog_files if not f.name.startswith("example_")]
    
    if len(backlog_files) >= max_backlog:
        return False, f"backlog already has {len(backlog_files)} items (limit: {max_backlog})"
    
    # Guard 3: cooldown check
    history = load_self_improve_history(work_root)
    if history.get("last_improve_timestamp"):
        try:
            last_improve = datetime.fromisoformat(history["last_improve_timestamp"].replace("Z", "+00:00"))
            if last_improve.tzinfo:
                last_improve = last_improve.replace(tzinfo=None)
            
            elapsed = datetime.now() - last_improve
            if elapsed < timedelta(hours=cooldown_hours):
                remaining = timedelta(hours=cooldown_hours) - elapsed
                return False, f"cooldown active (last improve: {elapsed}, remaining: {remaining})"
        except Exception as e:
            logger.warning(f"Failed to parse last_improve_timestamp: {e}")
    
    return True, None


def enqueue_generated_items(
    generated_items: List[WorkItem],
    backlog_dir: Path,
    work_root: Path
) -> int:
    """
    Uložit generated WorkItemy do backlogu
    
    Args:
        generated_items: List of generated WorkItems
        backlog_dir: Backlog directory
        work_root: Work root (for history)
    
    Returns:
        Number of items enqueued
    """
    if not generated_items:
        return 0
    
    backlog_dir = Path(backlog_dir)
    backlog_dir.mkdir(parents=True, exist_ok=True)
    
    today = datetime.now()
    timestamp_str = today.strftime("%Y%m%d_%H%M%S")
    
    enqueued = 0
    
    for item in generated_items:
        # Generate filename
        metadata = item.constraints.get("_metadata", {})
        reason = metadata.get("reason", "unknown")
        parent_id = metadata.get("parent_id", "unknown")
        
        safe_id = item.id.replace("/", "_").replace("\\", "_")[:50]
        # Use self_ prefix as requested
        rank = enqueued + 1
        filename = f"self_{timestamp_str}_{rank:02d}_{safe_id}.json"
        backlog_file = backlog_dir / filename
        
        try:
            item.save(backlog_file)
            logger.info(f"Enqueued self-improvement item: {filename} (reason: {reason})")
            enqueued += 1
        except Exception as e:
            logger.error(f"Failed to enqueue {filename}: {e}")
            continue
    
    # Update history
    if enqueued > 0:
        history = load_self_improve_history(work_root)
        history["last_improve_timestamp"] = datetime.now().isoformat() + "Z"
        history["last_improve_count"] = enqueued
        history["improve_history"] = history.get("improve_history", [])
        history["improve_history"].append({
            "timestamp": datetime.now().isoformat() + "Z",
            "count": enqueued,
            "items": [item.id for item in generated_items[:enqueued]]
        })
        # Keep only last 10 entries
        history["improve_history"] = history["improve_history"][-10:]
        save_self_improve_history(work_root, history)
    
    return enqueued


def maybe_generate_followups(
    work_item: WorkItem,
    run_result: Dict[str, Any],
    audit_path: Optional[Path],
    work_root: Path,
    max_backlog: int = 3,
    cooldown_hours: int = 6,
    max_chain_depth: int = 3,
    legacy_inventory_path: Optional[Path] = None
) -> int:
    """
    Main entry point: maybe generate follow-ups if guards pass
    
    Args:
        work_item: Completed work item
        run_result: Run result dict
        audit_path: Audit file path
        work_root: Work root directory
        max_backlog: Maximum backlog size
        cooldown_hours: Cooldown hours
        legacy_inventory_path: Optional legacy inventory path
    
    Returns:
        Number of items generated (0 if blocked)
    """
    # Check guards
    can_proceed, reason = gate_self_improvement(work_root, max_backlog, cooldown_hours)
    if not can_proceed:
        logger.debug(f"Self-improvement blocked: {reason}")
        return 0
    
    # Derive work items
    generated = derive_work_items_from_result(
        work_item=work_item,
        run_result=run_result,
        audit_path=audit_path,
        legacy_inventory_path=legacy_inventory_path,
        max_chain_depth=max_chain_depth
    )
    
    if not generated:
        logger.debug("No work items generated from result")
        return 0
    
    # Enqueue
    enqueued = enqueue_generated_items(generated, work_root / "backlog", work_root)
    
    return enqueued

