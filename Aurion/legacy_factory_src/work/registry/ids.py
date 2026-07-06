"""
Deterministic Contract ID Generation

contract_id je deterministicky odvozený z obsahu kontraktu:
- Canonical JSON serialization
- stable key ordering
- no whitespace
- UTF-8
- contract_id = sha256(canonical_json).hexdigest()[:16]
"""
import hashlib
import json
from typing import Dict, Any

from aurion.core.contract_format import ContractV1


def canonical_json_dumps(obj: Dict[str, Any]) -> bytes:
    """
    Canonical JSON serialization:
    - stable key ordering (sorted keys)
    - no whitespace
    - UTF-8 encoding
    
    Args:
        obj: Dictionary to serialize
        
    Returns:
        UTF-8 encoded bytes
    """
    return json.dumps(
        obj,
        sort_keys=True,
        ensure_ascii=False,
        separators=(',', ':'),  # No whitespace
        allow_nan=False
    ).encode('utf-8')


def compute_contract_id(contract: ContractV1) -> str:
    """
    Vypočítat deterministický contract_id z kontraktu.
    
    Pravidla:
    - stejný kontrakt → stejný contract_id
    - změněný kontrakt (i jeden znak) → jiný contract_id
    
    Args:
        contract: ContractV1 objekt
        
    Returns:
        contract_id (16 hex chars)
    """
    # Převést kontrakt na dict
    contract_dict = contract.to_dict()
    
    # Canonical JSON serialization
    canonical_json = canonical_json_dumps(contract_dict)
    
    # SHA256 hash
    hash_obj = hashlib.sha256(canonical_json)
    hash_hex = hash_obj.hexdigest()
    
    # Prvních 16 znaků
    contract_id = hash_hex[:16]
    
    return contract_id

