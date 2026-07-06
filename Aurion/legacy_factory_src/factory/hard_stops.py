"""
AURION HARD STOPS v1.0 - Predefined Stop Conditions

Hard stops for safety:
- 3 consecutive ROLLBACKs on same workitem ID
- Soak stop conditions (max cycles, max time, max consecutive fails)
"""
import logging
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime, timedelta
from pathlib import Path

logger = logging.getLogger(__name__)

# Hard stop thresholds
MAX_CONSECUTIVE_ROLLBACKS = 3
DEFAULT_MAX_SOAK_CYCLES = 100
DEFAULT_MAX_SOAK_TIME_HOURS = 24
DEFAULT_MAX_CONSECUTIVE_FAILS = 5
DEFAULT_MAX_CONSECUTIVE_INCONCLUSIVE = 10


class HardStopTracker:
    """
    Track hard stop conditions across cycles
    """
    
    def __init__(self, work_root: Path):
        """
        Args:
            work_root: Work root directory
        """
        self.work_root = Path(work_root)
        self.rollback_history: Dict[str, List[str]] = {}  # workitem_id -> list of run_ids
        self.consecutive_fails = 0
        self.consecutive_inconclusive = 0
        self.total_cycles = 0
        self.start_time: Optional[datetime] = None
    
    def check_hard_stop_rollback(
        self,
        workitem_id: Optional[str],
        run_id: str,
        exit_code: int
    ) -> Tuple[bool, Optional[str]]:
        """
        Check if 3 consecutive ROLLBACKs on same workitem (HARD STOP)
        
        Args:
            workitem_id: Workitem ID (or goal_id)
            run_id: Current run ID
            exit_code: Exit code (1 = FAIL_SAFE/ROLLBACK)
        
        Returns:
            (should_stop, reason)
        """
        if exit_code != 1:  # Not a ROLLBACK
            # Reset counter for this workitem
            if workitem_id:
                self.rollback_history.pop(workitem_id, None)
            return False, None
        
        if not workitem_id:
            # No workitem ID - cannot track
            return False, None
        
        # Track rollback
        if workitem_id not in self.rollback_history:
            self.rollback_history[workitem_id] = []
        
        self.rollback_history[workitem_id].append(run_id)
        
        # Check if threshold reached
        if len(self.rollback_history[workitem_id]) >= MAX_CONSECUTIVE_ROLLBACKS:
            reason = (
                f"HARD_STOP: {MAX_CONSECUTIVE_ROLLBACKS} consecutive ROLLBACKs "
                f"on workitem '{workitem_id}'. "
                f"Run IDs: {', '.join(self.rollback_history[workitem_id][-MAX_CONSECUTIVE_ROLLBACKS:])}"
            )
            logger.error(f"[HARD_STOP] {reason}")
            return True, reason
        
        return False, None
    
    def check_soak_stop_conditions(
        self,
        exit_code: int,
        max_cycles: Optional[int] = None,
        max_time_hours: Optional[float] = None,
        max_consecutive_fails: Optional[int] = None,
        max_consecutive_inconclusive: Optional[int] = None
    ) -> Tuple[bool, Optional[str]]:
        """
        Check soak stop conditions
        
        Args:
            exit_code: Exit code (0=PASS, 1=FAIL_SAFE, 2=INCONCLUSIVE, 3=HARD_FAIL)
            max_cycles: Maximum cycles (default: DEFAULT_MAX_SOAK_CYCLES)
            max_time_hours: Maximum time in hours (default: DEFAULT_MAX_SOAK_TIME_HOURS)
            max_consecutive_fails: Max consecutive fails (default: DEFAULT_MAX_CONSECUTIVE_FAILS)
            max_consecutive_inconclusive: Max consecutive inconclusive (default: DEFAULT_MAX_CONSECUTIVE_INCONCLUSIVE)
        
        Returns:
            (should_stop, reason)
        """
        if self.start_time is None:
            self.start_time = datetime.now()
        
        self.total_cycles += 1
        
        # Update consecutive counters
        if exit_code == 0:  # PASS
            self.consecutive_fails = 0
            self.consecutive_inconclusive = 0
        elif exit_code == 1 or exit_code == 3:  # FAIL_SAFE or HARD_FAIL
            self.consecutive_fails += 1
            self.consecutive_inconclusive = 0
        elif exit_code == 2:  # INCONCLUSIVE
            self.consecutive_inconclusive += 1
            self.consecutive_fails = 0
        
        # Check max cycles
        max_cycles = max_cycles or DEFAULT_MAX_SOAK_CYCLES
        if self.total_cycles >= max_cycles:
            reason = f"SOAK_STOP: Maximum cycles reached ({self.total_cycles}/{max_cycles})"
            logger.info(f"[HARD_STOP] {reason}")
            return True, reason
        
        # Check max time
        max_time_hours = max_time_hours or DEFAULT_MAX_SOAK_TIME_HOURS
        elapsed_hours = (datetime.now() - self.start_time).total_seconds() / 3600
        if elapsed_hours >= max_time_hours:
            reason = f"SOAK_STOP: Maximum time reached ({elapsed_hours:.1f}h/{max_time_hours}h)"
            logger.info(f"[HARD_STOP] {reason}")
            return True, reason
        
        # Check max consecutive fails
        max_consecutive_fails = max_consecutive_fails or DEFAULT_MAX_CONSECUTIVE_FAILS
        if self.consecutive_fails >= max_consecutive_fails:
            reason = f"SOAK_STOP: Maximum consecutive fails reached ({self.consecutive_fails}/{max_consecutive_fails})"
            logger.warning(f"[HARD_STOP] {reason}")
            return True, reason
        
        # Check max consecutive inconclusive
        max_consecutive_inconclusive = max_consecutive_inconclusive or DEFAULT_MAX_CONSECUTIVE_INCONCLUSIVE
        if self.consecutive_inconclusive >= max_consecutive_inconclusive:
            reason = f"SOAK_STOP: Maximum consecutive inconclusive reached ({self.consecutive_inconclusive}/{max_consecutive_inconclusive})"
            logger.info(f"[HARD_STOP] {reason}")
            return True, reason
        
        return False, None
    
    def get_stats(self) -> Dict[str, Any]:
        """Get current statistics"""
        elapsed_hours = 0
        if self.start_time:
            elapsed_hours = (datetime.now() - self.start_time).total_seconds() / 3600
        
        return {
            "total_cycles": self.total_cycles,
            "consecutive_fails": self.consecutive_fails,
            "consecutive_inconclusive": self.consecutive_inconclusive,
            "elapsed_hours": elapsed_hours,
            "rollback_history": {
                workitem_id: len(run_ids)
                for workitem_id, run_ids in self.rollback_history.items()
            }
        }

