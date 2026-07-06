"""
AURION CORE LOCK v1.0 - Protected Core Files

CORE_LOCK.json defines what cannot be changed without --override-core-lock TOKEN
"""
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

# Default core lock paths
DEFAULT_CORE_LOCK_PATHS = [
    "aurion/core/",
    "aurion/__main__.py",  # Entry point
    "aurion/factory/proof.py",  # Proof system
    "aurion/factory/core_lock.py",  # This file
    "aurion/core/audit_format.py",  # Audit logger
    "work/ledger/",  # Ledger
    "tests/",  # Test harness
    "aurion/factory/goal_policy.py",  # Policy parser
]


def load_core_lock(project_root: Path) -> Dict[str, Any]:
    """
    Load CORE_LOCK.json
    
    Args:
        project_root: Project root
    
    Returns:
        Core lock configuration
    """
    core_lock_path = project_root / "CORE_LOCK.json"
    
    if core_lock_path.exists():
        try:
            with open(core_lock_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"[CORE_LOCK] Failed to load CORE_LOCK.json: {e}, using defaults")
    
    # Default core lock
    return {
        "version": "1.0",
        "locked_paths": DEFAULT_CORE_LOCK_PATHS,
        "entrypoints": ["aurion/__main__.py", "tools/run_factory.ps1"],
        "proof_verify": ["aurion/factory/proof.py"],
        "audit_logger": ["aurion/core/audit_format.py"],
        "ledger": ["work/ledger/"],
        "test_harness": ["tests/"],
        "policy_parser": ["aurion/factory/goal_policy.py"]
    }


def check_core_lock_violation(
    project_root: Path,
    target_repo: Path,
    changed_files: List[str],
    override_token: Optional[str] = None
) -> tuple[bool, Optional[str], Optional[str]]:
    """
    Check if any changed files violate core lock
    
    Args:
        project_root: Project root
        target_repo: Target repository
        changed_files: List of changed file paths (relative to target_repo)
        override_token: Override token (if provided)
    
    Returns:
        (is_violated, violation_message, token_used)
        If violated and no token: (True, message, None)
        If violated but token provided: (False, None, token)
        If not violated: (False, None, None)
    """
    core_lock = load_core_lock(project_root)
    locked_paths = core_lock.get("locked_paths", [])
    
    violations = []
    for changed_file in changed_files:
        # Normalize path
        normalized = changed_file.replace("\\", "/")
        
        for locked_path in locked_paths:
            # Check if path matches locked path
            if normalized.startswith(locked_path) or normalized == locked_path:
                violations.append(changed_file)
                break
    
    if violations and not override_token:
        violation_files = ", ".join(violations)
        return True, f"CORE_LOCK_VIOLATION: Protected files modified: {violation_files}. Use --override-core-lock TOKEN to override.", None
    
    if violations and override_token:
        # Token provided - log it but allow
        # KROK 8: Never print token, only hash
        import hashlib
        token_hash = hashlib.sha256(override_token.encode()).hexdigest()[:16]
        logger.warning(f"[CORE_LOCK] Core lock override with token hash: {token_hash}...")
        return False, None, override_token
    
    return False, None, None


def save_core_lock(project_root: Path, core_lock: Dict[str, Any]) -> None:
    """Save CORE_LOCK.json"""
    core_lock_path = project_root / "CORE_LOCK.json"
    with open(core_lock_path, 'w', encoding='utf-8') as f:
        json.dump(core_lock, f, indent=2, ensure_ascii=False)
    logger.info(f"[CORE_LOCK] Saved core lock: {core_lock_path}")

