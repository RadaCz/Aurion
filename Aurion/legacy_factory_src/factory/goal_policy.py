"""
AURION GOAL POLICY v1.0 - Deterministic Goal Selection

Single function: choose_goal_source_policy()

Policies:
- contract_only
- meta_only
- backlog_only
- mixed

Mixed has MANDATORY order:
1. contract (if pending)
2. meta-goal
3. backlog
4. none → INCONCLUSIVE

❌ Contract NEVER skipped.
"""
import logging
from typing import Optional, Dict, Any, Tuple
from pathlib import Path

logger = logging.getLogger(__name__)


def choose_goal_source_policy(
    policy: str,
    project_root: Path,
    work_root: Path,
    contract_path: Optional[Path] = None
) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """
    Choose goal source based on policy (DETERMINISTIC)
    
    SINGLE SOURCE OF TRUTH for goal selection.
    
    Args:
        policy: Policy name (contract_only, meta_only, backlog_only, mixed)
        project_root: Project root
        work_root: Work root
        contract_path: Path to contract file (if any)
    
    Returns:
        (goal_source, goal_id, goal_text, why_this_goal)
        Returns (None, None, None, None) if no goal found (INCONCLUSIVE)
    
    Raises:
        RuntimeError: If policy is unknown (HARD FAIL - no fallback)
    """
    # Validate policy
    valid_policies = {"contract_only", "meta_only", "backlog_only", "mixed"}
    if policy not in valid_policies:
        error_msg = f"Unknown goal policy: {policy}. Valid policies: {valid_policies}"
        logger.error(f"[GOAL_POLICY] HARD FAIL: {error_msg}")
        raise RuntimeError(error_msg)
    
    if policy == "contract_only":
        return _choose_contract_goal(contract_path, project_root)
    
    elif policy == "meta_only":
        return _choose_meta_goal(project_root)
    
    elif policy == "backlog_only":
        return _choose_backlog_goal(work_root)
    
    elif policy == "mixed":
        # MANDATORY ORDER: contract → meta → backlog → none
        # Contract NEVER skipped if pending
        
        # 1. Contract (if pending) - NEVER SKIPPED
        goal_source, goal_id, goal_text, why = _choose_contract_goal(contract_path, project_root)
        if goal_source:
            return goal_source, goal_id, goal_text, why
        
        # 2. Meta-goal
        goal_source, goal_id, goal_text, why = _choose_meta_goal(project_root)
        if goal_source:
            return goal_source, goal_id, goal_text, why
        
        # 3. Backlog
        goal_source, goal_id, goal_text, why = _choose_backlog_goal(work_root)
        if goal_source:
            return goal_source, goal_id, goal_text, why
        
        # 4. None → INCONCLUSIVE
        return None, None, None, "No goal available (contract, meta, backlog all empty)"
    
    # Should never reach here (policy validated above)
    raise RuntimeError(f"Unreachable code in choose_goal_source_policy: {policy}")


def _choose_contract_goal(contract_path: Optional[Path], project_root: Path) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """
    Choose goal from contract
    
    Contract is pending if:
    - File exists
    - Has status: "pending" (if status field exists)
    - Or has goal field (if no status field)
    """
    # Try multiple contract locations
    contract_paths = []
    if contract_path:
        contract_paths.append(contract_path)
    
    # Standard locations
    contract_paths.extend([
        project_root / "contracts" / "active.json",
        project_root / "work" / "contract" / "current.json",
        project_root / "sample_contract.json"
    ])
    
    for path in contract_paths:
        if path and path.exists():
            try:
                import json
                with open(path, 'r', encoding='utf-8') as f:
                    contract = json.load(f)
                
                # Check if contract is pending
                status = contract.get("status", "pending")  # Default to pending if no status
                if status != "pending":
                    continue  # Skip non-pending contracts
                
                goal = contract.get("goal", "")
                contract_id = contract.get("header", {}).get("contract_id", f"contract_{path.stem}")
                
                if goal:
                    return "contract", contract_id, goal, f"Contract pending: {path}"
            except Exception as e:
                logger.warning(f"[GOAL_POLICY] Failed to load contract {path}: {e}")
                continue
    
    return None, None, None, None


def _choose_meta_goal(project_root: Path) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """Choose goal from meta-goal file"""
    meta_goal_path = project_root / "meta_goal.json"
    
    if meta_goal_path.exists():
        try:
            import json
            with open(meta_goal_path, 'r', encoding='utf-8') as f:
                meta = json.load(f)
            
            goal = meta.get("goal", "")
            goal_id = meta.get("goal_id", "meta_goal")
            
            if goal:
                return "meta", goal_id, goal, f"Meta-goal available: {meta_goal_path}"
        except Exception as e:
            logger.warning(f"[GOAL_POLICY] Failed to load meta-goal: {e}")
    
    return None, None, None, None


def _choose_backlog_goal(work_root: Path) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """Choose goal from backlog"""
    from aurion.work.backlog import BacklogManager
    
    backlog = BacklogManager(work_root)
    work_item = backlog.get_next_work_item()
    
    if work_item:
        return "backlog", work_item.id, work_item.goal, f"Backlog item available: {work_item.id}"
    
    return None, None, None, None

