"""
Run Ledger Schema

Definice schématu pro ledger entries.
"""
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Dict, Any, Optional


@dataclass
class LedgerEntry:
    """
    Ledger entry schema.
    
    Povinná pole:
    - run_id
    - started_at
    - ended_at
    - duration_ms
    - mode
    - contract_id
    - goal_summary
    - verdict
    - validation_summary
    - diff_summary
    - proof_path (nebo proof_hash)
    - audit_path (nebo audit_id)
    - stop_reason (nullable)
    - schema_version
    """
    run_id: str
    started_at: str  # ISO format
    ended_at: str  # ISO format
    duration_ms: int
    mode: str  # "dry", "n-cycles", "soak", "ci"
    contract_id: str
    goal_summary: str
    verdict: str  # "FREEZE", "ROLLBACK", "INCONCLUSIVE", "CONTINUE_ALLOWED"
    validation_summary: Dict[str, int]  # {"passed": 1, "failed": 0, "skipped": 0}
    diff_summary: Dict[str, Any]  # {"files_changed": 0, "lines_changed": 0} nebo hash
    proof_path: Optional[str] = None
    proof_hash: Optional[str] = None
    audit_path: Optional[str] = None
    audit_id: Optional[str] = None
    stop_reason: Optional[str] = None
    schema_version: str = "1.0"
    
    def to_dict(self) -> Dict[str, Any]:
        """Převést na dict pro JSON serializaci"""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'LedgerEntry':
        """Vytvořit z dict"""
        return cls(**data)
    
    def validate(self) -> tuple[bool, list]:
        """
        Validovat entry.
        
        Returns:
            (is_valid, list_of_errors)
        """
        errors = []
        
        # Povinná pole
        if not self.run_id:
            errors.append("run_id is required")
        
        if not self.contract_id:
            errors.append("contract_id is required")
        
        if not self.verdict:
            errors.append("verdict is required")
        
        # Verdict musí být validní
        valid_verdicts = ["FREEZE", "ROLLBACK", "INCONCLUSIVE", "CONTINUE_ALLOWED"]
        if self.verdict not in valid_verdicts:
            errors.append(f"verdict must be one of {valid_verdicts}, got {self.verdict}")
        
        # Validation summary musí mít správné klíče
        required_keys = {"passed", "failed", "skipped"}
        if not all(k in self.validation_summary for k in required_keys):
            errors.append(f"validation_summary must contain {required_keys}")
        
        # Diff summary musí mít alespoň files_changed nebo hash
        if "files_changed" not in self.diff_summary and "hash" not in self.diff_summary:
            errors.append("diff_summary must contain 'files_changed' or 'hash'")
        
        return len(errors) == 0, errors

