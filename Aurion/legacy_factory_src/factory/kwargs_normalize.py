"""
Factory Kwargs Normalization

Normalizes kwargs passed to run_factory_loop to prevent mismatches.
"""
import hashlib
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

# Known kwargs for run_factory_loop
KNOWN_KWARGS = {
    'work_root',
    'project_root',
    'target_repo',
    'poll_interval',
    'max_jobs',
    'once',
    'loop_forever',
    'skip_self_check',
    'allow_core_changes',
    'seed_legacy',
    'seed_products',  # Product seeding (default: ON)
    'self_improve',
    'self_improve_max_backlog',
    'self_improve_cooldown_hours',
    'self_improve_max_chain_depth',
    'override_core_lock_token'  # Note: normalized from override_core_lock
}


def normalize_factory_kwargs(kwargs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalize kwargs for run_factory_loop.
    
    Rules:
    - override_core_lock (token) → override_core_lock_token (but NOT passed to factory)
    - Remove unknown kwargs (log warning)
    - Never print raw token (only hash)
    
    CONTRACT: override_core_lock_token is NOT in KNOWN_KWARGS
    - It's normalized but removed (not passed to run_factory_loop)
    - canonical_runner uses it for core lock checks, not factory
    
    Args:
        kwargs: Raw kwargs dict
        
    Returns:
        Normalized kwargs dict (override_core_lock_token removed)
    """
    normalized = {}
    
    # Handle override_core_lock → override_core_lock_token
    # CONTRACT: This is normalized but NOT passed to run_factory_loop
    # canonical_runner uses it for core lock checks, not factory
    if 'override_core_lock' in kwargs:
        token = kwargs.pop('override_core_lock')
        if token:
            # Log only hash (never raw token)
            token_hash = hashlib.sha256(str(token).encode('utf-8')).hexdigest()[:16]
            # KROK 8: Never print token, only hash
            logger.warning(f"[KWARGS] Core lock override token provided (hash: {token_hash}...)")
            # NOTE: override_core_lock_token is NOT added to normalized (not passed to factory)
            # It's handled by canonical_runner for core lock checks
    
    # Copy known kwargs
    for key, value in kwargs.items():
        if key in KNOWN_KWARGS:
            normalized[key] = value
        else:
            logger.warning(f"[KWARGS] Unknown kwarg '{key}' will be ignored (not passed to run_factory_loop)")
    
    return normalized

