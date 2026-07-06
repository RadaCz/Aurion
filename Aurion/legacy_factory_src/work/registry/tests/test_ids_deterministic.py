"""
Test: Deterministic Contract ID Generation

Tento test garantuje, že:
- stejný kontrakt → stejné contract_id
- jiný kontrakt → jiné contract_id
"""
import pytest
from datetime import datetime

from aurion.core.contract_format import ContractV1, ContractHeader, ContractLimits
from aurion.work.registry.ids import compute_contract_id


def test_same_contract_same_id():
    """Test: Stejný kontrakt → stejné contract_id"""
    # Vytvořit kontrakt
    header = ContractHeader(
        contract_id="test",
        version="1.0",
        goal="Test goal",
        scope=["."],
        forbidden=[],
        limits=ContractLimits(max_iterations=1, global_timeout_seconds=300),
        owner="test",
        created_at="2024-01-01T00:00:00Z"
    )
    contract1 = ContractV1(header=header, invariants=[], validation_set=[], success_criteria=[])
    
    # Vytvořit stejný kontrakt znovu
    header2 = ContractHeader(
        contract_id="test",
        version="1.0",
        goal="Test goal",
        scope=["."],
        forbidden=[],
        limits=ContractLimits(max_iterations=1, global_timeout_seconds=300),
        owner="test",
        created_at="2024-01-01T00:00:00Z"
    )
    contract2 = ContractV1(header=header2, invariants=[], validation_set=[], success_criteria=[])
    
    # Vypočítat contract_id
    id1 = compute_contract_id(contract1)
    id2 = compute_contract_id(contract2)
    
    # Měly by být stejné
    assert id1 == id2, "Same contract must produce same contract_id"


def test_different_contract_different_id():
    """Test: Jiný kontrakt → jiné contract_id"""
    # Vytvořit kontrakt 1
    header1 = ContractHeader(
        contract_id="test1",
        version="1.0",
        goal="Test goal 1",
        scope=["."],
        forbidden=[],
        limits=ContractLimits(max_iterations=1, global_timeout_seconds=300),
        owner="test",
        created_at="2024-01-01T00:00:00Z"
    )
    contract1 = ContractV1(header=header1, invariants=[], validation_set=[], success_criteria=[])
    
    # Vytvořit kontrakt 2 (jiný goal)
    header2 = ContractHeader(
        contract_id="test2",
        version="1.0",
        goal="Test goal 2",  # Jiný goal
        scope=["."],
        forbidden=[],
        limits=ContractLimits(max_iterations=1, global_timeout_seconds=300),
        owner="test",
        created_at="2024-01-01T00:00:00Z"
    )
    contract2 = ContractV1(header=header2, invariants=[], validation_set=[], success_criteria=[])
    
    # Vypočítat contract_id
    id1 = compute_contract_id(contract1)
    id2 = compute_contract_id(contract2)
    
    # Měly by být různé
    assert id1 != id2, "Different contracts must produce different contract_ids"


def test_contract_id_changes_with_single_character():
    """Test: Změna jednoho znaku → jiné contract_id"""
    # Vytvořit kontrakt
    header1 = ContractHeader(
        contract_id="test",
        version="1.0",
        goal="Test goal",
        scope=["."],
        forbidden=[],
        limits=ContractLimits(max_iterations=1, global_timeout_seconds=300),
        owner="test",
        created_at="2024-01-01T00:00:00Z"
    )
    contract1 = ContractV1(header=header1, invariants=[], validation_set=[], success_criteria=[])
    
    # Vytvořit kontrakt s jednou změnou (goal)
    header2 = ContractHeader(
        contract_id="test",
        version="1.0",
        goal="Test goal!",  # Přidán vykřičník
        scope=["."],
        forbidden=[],
        limits=ContractLimits(max_iterations=1, global_timeout_seconds=300),
        owner="test",
        created_at="2024-01-01T00:00:00Z"
    )
    contract2 = ContractV1(header=header2, invariants=[], validation_set=[], success_criteria=[])
    
    # Vypočítat contract_id
    id1 = compute_contract_id(contract1)
    id2 = compute_contract_id(contract2)
    
    # Měly by být různé
    assert id1 != id2, "Single character change must produce different contract_id"

