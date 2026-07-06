"""
Proof Bundle Schema

Definice schématu pro proof.json manifest.
"""
from dataclasses import dataclass, asdict
from typing import Dict, Any


@dataclass
class ProofManifest:
    """
    Proof manifest schema.
    
    Povinná pole:
    - proof_version
    - run_id
    - contract_id
    - verdict
    - started_at
    - ended_at
    - duration_ms
    - ledger_entry_hash
    - contract_hash
    - diff_hash
    - environment_hash
    - bundle_hash
    - schema_version
    """
    proof_version: str
    run_id: str
    contract_id: str
    verdict: str  # FREEZE, ROLLBACK, INCONCLUSIVE, CONTINUE_ALLOWED
    started_at: str  # ISO format
    ended_at: str  # ISO format
    duration_ms: int
    ledger_entry_hash: str
    contract_hash: str
    diff_hash: str
    environment_hash: str
    bundle_hash: str
    schema_version: str = "1.0"
    
    def to_dict(self) -> Dict[str, Any]:
        """Převést na dict pro JSON serializaci"""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ProofManifest':
        """Vytvořit z dict"""
        return cls(**data)
    
    def validate(self) -> tuple[bool, list]:
        """
        Validovat manifest.
        
        Returns:
            (is_valid, list_of_errors)
        """
        errors = []
        
        # Povinná pole
        required_fields = [
            "proof_version", "run_id", "contract_id", "verdict",
            "started_at", "ended_at", "duration_ms",
            "ledger_entry_hash", "contract_hash", "diff_hash",
            "environment_hash", "bundle_hash", "schema_version"
        ]
        
        for field in required_fields:
            if not getattr(self, field, None):
                errors.append(f"Missing required field: {field}")
        
        # Verdict musí být validní
        valid_verdicts = ["FREEZE", "ROLLBACK", "INCONCLUSIVE", "CONTINUE_ALLOWED"]
        if self.verdict not in valid_verdicts:
            errors.append(f"verdict must be one of {valid_verdicts}, got {self.verdict}")
        
        return len(errors) == 0, errors

