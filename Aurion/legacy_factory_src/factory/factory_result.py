"""
Factory Loop Result - Clear semantics for factory execution outcomes
"""
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class FactoryLoopStatus(Enum):
    """Status of factory loop execution"""
    PASS = "PASS"  # Jobs processed successfully
    INCONCLUSIVE = "INCONCLUSIVE"  # No jobs processed (backlog empty, no goal)
    FAIL_SAFE = "FAIL_SAFE"  # Jobs processed but rolled back
    HARD_FAIL = "HARD_FAIL"  # Critical error (core lock violation, etc.)


@dataclass
class FactoryLoopResult:
    """
    Result of factory loop execution
    
    Attributes:
        jobs_processed: Number of jobs processed (>= 0)
        status: Execution status (PASS, INCONCLUSIVE, FAIL_SAFE, HARD_FAIL)
        failure_reason: Optional reason for failure (if status != PASS)
    """
    jobs_processed: int
    status: FactoryLoopStatus
    failure_reason: Optional[str] = None
    
    def to_exit_code(self) -> int:
        """
        Convert to exit code:
        - PASS -> 0
        - INCONCLUSIVE -> 2
        - FAIL_SAFE -> 1
        - HARD_FAIL -> 3
        """
        mapping = {
            FactoryLoopStatus.PASS: 0,
            FactoryLoopStatus.INCONCLUSIVE: 2,
            FactoryLoopStatus.FAIL_SAFE: 1,
            FactoryLoopStatus.HARD_FAIL: 3
        }
        return mapping[self.status]

