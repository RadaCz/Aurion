"""
AURION SETTLE DETECTOR v1.0 - Robust Change Detection

Extracted from cursor exec for reuse across executors.
Handles timeout, retry, and safe abort with evidence.
"""
import logging
import time
from pathlib import Path
from typing import Dict, Any, Optional, List, Callable, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)

# Default timeouts
DEFAULT_SETTLE_SECONDS = 3
DEFAULT_TIMEOUT_SECONDS = 900  # 15 minutes
DEFAULT_CHECK_INTERVAL = 2  # Check every 2 seconds
DEFAULT_MAX_RETRIES = 3


class SettleDetector:
    """
    Settle Detector - Robust change detection with settle period
    
    Detects changes, waits for settle period, and verifies stability.
    Supports timeout, retry, and safe abort with evidence collection.
    """
    
    def __init__(
        self,
        workspace_path: Path,
        settle_seconds: float = DEFAULT_SETTLE_SECONDS,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        check_interval: float = DEFAULT_CHECK_INTERVAL,
        max_retries: int = DEFAULT_MAX_RETRIES
    ):
        """
        Args:
            workspace_path: Workspace path to monitor
            settle_seconds: Seconds to wait after change detection
            timeout_seconds: Maximum time to wait for changes
            check_interval: Interval between checks (seconds)
            max_retries: Maximum retries on failure
        """
        self.workspace_path = Path(workspace_path).resolve()
        self.settle_seconds = settle_seconds
        self.timeout_seconds = timeout_seconds
        self.check_interval = check_interval
        self.max_retries = max_retries
    
    def detect_changes_with_settle(
        self,
        initial_state: Dict[str, Any],
        change_checker: Callable[[Path], Tuple[bool, List[str], Dict[str, Any]]],
        stability_checker: Optional[Callable[[Path, Dict[str, Any], Dict[str, Any]], bool]] = None
    ) -> Dict[str, Any]:
        """
        Detect changes with settle period and stability verification
        
        Args:
            initial_state: Initial state snapshot
            change_checker: Function that checks for changes
                Returns: (has_changes, changed_files, current_state)
            stability_checker: Optional function to verify stability
                Returns: True if stable
        
        Returns:
            Dict with:
                - status: "success" | "timeout" | "error"
                - changed: bool
                - changed_files: List[str]
                - current_state: Dict
                - error_type: Optional[str]
                - error_message: Optional[str]
                - evidence: Dict (screenshots, logs, etc.)
        """
        start_time = time.time()
        evidence = {
            "start_time": datetime.now().isoformat() + "Z",
            "checks": [],
            "settle_attempts": []
        }
        
        last_state = initial_state
        retry_count = 0
        
        while time.time() - start_time < self.timeout_seconds:
            # Check for changes
            try:
                has_changes, changed_files, current_state = change_checker(self.workspace_path)
                evidence["checks"].append({
                    "timestamp": datetime.now().isoformat() + "Z",
                    "has_changes": has_changes,
                    "changed_files": changed_files,
                    "elapsed": time.time() - start_time
                })
                
                if has_changes:
                    # Changes detected - wait for settle period
                    logger.info(f"[SETTLE] Changes detected: {len(changed_files)} file(s), waiting {self.settle_seconds}s for settle...")
                    time.sleep(self.settle_seconds)
                    
                    # Re-check for stability
                    has_changes_after, changed_files_after, state_after = change_checker(self.workspace_path)
                    evidence["settle_attempts"].append({
                        "timestamp": datetime.now().isoformat() + "Z",
                        "has_changes_after": has_changes_after,
                        "changed_files_after": changed_files_after
                    })
                    
                    # Check stability
                    is_stable = True
                    if stability_checker:
                        is_stable = stability_checker(self.workspace_path, current_state, state_after)
                    elif has_changes_after and changed_files_after == changed_files:
                        # Simple stability: same files changed
                        is_stable = True
                    else:
                        # Different files or no changes after settle - might be unstable
                        is_stable = False
                    
                    if is_stable:
                        # Stable - changes confirmed
                        logger.info(f"[SETTLE] Changes confirmed after settle: {len(changed_files)} file(s)")
                        evidence["end_time"] = datetime.now().isoformat() + "Z"
                        evidence["elapsed_seconds"] = time.time() - start_time
                        return {
                            "status": "success",
                            "changed": True,
                            "changed_files": changed_files,
                            "current_state": state_after,
                            "error_type": None,
                            "error_message": None,
                            "evidence": evidence
                        }
                    else:
                        # Unstable - retry if within limits
                        retry_count += 1
                        if retry_count >= self.max_retries:
                            logger.warning(f"[SETTLE] Changes unstable after {retry_count} retries")
                            evidence["end_time"] = datetime.now().isoformat() + "Z"
                            evidence["elapsed_seconds"] = time.time() - start_time
                            return {
                                "status": "error",
                                "changed": False,
                                "changed_files": [],
                                "current_state": state_after,
                                "error_type": "SETTLE_UNSTABLE",
                                "error_message": f"Changes detected but unstable after {retry_count} retries",
                                "evidence": evidence
                            }
                        logger.info(f"[SETTLE] Changes unstable, retrying ({retry_count}/{self.max_retries})...")
                        time.sleep(self.check_interval)
                        continue
                
                # No changes yet - wait and check again
                time.sleep(self.check_interval)
                
            except Exception as e:
                logger.error(f"[SETTLE] Error during change detection: {e}", exc_info=True)
                evidence["errors"] = evidence.get("errors", [])
                evidence["errors"].append({
                    "timestamp": datetime.now().isoformat() + "Z",
                    "error": str(e),
                    "elapsed": time.time() - start_time
                })
                
                retry_count += 1
                if retry_count >= self.max_retries:
                    evidence["end_time"] = datetime.now().isoformat() + "Z"
                    evidence["elapsed_seconds"] = time.time() - start_time
                    return {
                        "status": "error",
                        "changed": False,
                        "changed_files": [],
                        "current_state": last_state,
                        "error_type": "SETTLE_ERROR",
                        "error_message": f"Error during change detection: {e}",
                        "evidence": evidence
                    }
                time.sleep(self.check_interval)
        
        # Timeout - no changes detected
        logger.warning(f"[SETTLE] Timeout waiting for changes after {self.timeout_seconds}s")
        evidence["end_time"] = datetime.now().isoformat() + "Z"
        evidence["elapsed_seconds"] = time.time() - start_time
        return {
            "status": "timeout",
            "changed": False,
            "changed_files": [],
            "current_state": last_state,
            "error_type": "SETTLE_TIMEOUT",
            "error_message": f"No changes detected within {self.timeout_seconds}s",
            "evidence": evidence
        }
    
    def safe_abort(
        self,
        reason: str,
        evidence: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Safe abort with evidence collection
        
        Args:
            reason: Reason for abort
            evidence: Additional evidence (screenshots, logs, etc.)
        
        Returns:
            Abort result dict
        """
        abort_evidence = {
            "abort_time": datetime.now().isoformat() + "Z",
            "reason": reason,
            "evidence": evidence or {}
        }
        
        logger.warning(f"[SETTLE] Safe abort: {reason}")
        
        return {
            "status": "aborted",
            "changed": False,
            "changed_files": [],
            "current_state": {},
            "error_type": "SAFE_ABORT",
            "error_message": reason,
            "evidence": abort_evidence
        }

