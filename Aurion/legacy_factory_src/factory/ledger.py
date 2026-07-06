"""
AURION CHANGE LEDGER v1.0 - Append-Only History

work/ledger/change_ledger.jsonl

Each cycle = 1 record:
- RUN_ID
- goal_id + source
- diff hash
- test summary
- proof hash
- outcome

❌ No rewriting history
❌ If cannot write → HARD FAIL
"""
import json
import hashlib
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)


def append_to_ledger(
    ledger_dir: Path,
    run_id: str,
    goal_id: Optional[str],
    goal_source: str,
    diff_hash: Optional[str],
    test_summary: Dict[str, Any],
    proof_hash: Optional[str],
    outcome: str,  # PASS, FAIL_SAFE, INCONCLUSIVE, HARD_FAIL
    exit_code: int,
    core_lock_override_token: Optional[str] = None
) -> None:
    """
    Append record to change ledger (APPEND-ONLY)
    
    Args:
        ledger_dir: Ledger directory (work/ledger/)
        run_id: RUN_ID
        goal_id: Goal ID
        goal_source: Goal source
        diff_hash: Hash of diff
        test_summary: Test results summary
        proof_hash: Hash of proof.json
        outcome: Outcome string
        exit_code: Exit code
    
    Raises:
        RuntimeError: If cannot write (HARD FAIL)
    """
    ledger_dir.mkdir(parents=True, exist_ok=True)
    ledger_path = ledger_dir / "change_ledger.jsonl"
    
    record = {
        "timestamp": datetime.now().isoformat() + "Z",
        "run_id": run_id,
        "goal_id": goal_id,
        "goal_source": goal_source,
        "diff_hash": diff_hash,
        "test_summary": test_summary,
        "proof_hash": proof_hash,
        "outcome": outcome,
        "exit_code": exit_code,
        "core_lock_override_token": core_lock_override_token
    }
    
    try:
        # Append-only write
        with open(ledger_path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(record, ensure_ascii=False) + '\n')
        
        logger.info(f"[LEDGER] Appended record: {run_id}")
    except Exception as e:
        # Cannot write → HARD FAIL
        error_msg = f"Cannot write to ledger: {e}"
        logger.error(f"[LEDGER] HARD FAIL: {error_msg}")
        raise RuntimeError(error_msg) from e


def compute_proof_hash(proof_path: Path) -> Optional[str]:
    """Compute hash of proof.json"""
    if not proof_path.exists():
        return None
    
    try:
        with open(proof_path, 'rb') as f:
            content = f.read()
        return hashlib.sha256(content).hexdigest()
    except Exception as e:
        logger.warning(f"[LEDGER] Failed to compute proof hash: {e}")
        return None

