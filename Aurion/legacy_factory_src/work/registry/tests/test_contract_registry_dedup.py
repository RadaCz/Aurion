"""
Test: Contract Registry Deduplication

Tento test garantuje, že:
- stejný kontrakt se uloží jen jednou
- index nemá duplicitu
"""
import pytest
import tempfile
from pathlib import Path
from datetime import datetime

from aurion.core.contract_format import ContractV1, ContractHeader, ContractLimits
from aurion.work.registry.contract_registry import ContractRegistry


def test_registry_dedup_same_contract():
    """Test: Stejný kontrakt se uloží jen jednou"""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        registry = ContractRegistry(work_root)
        
        # Vytvořit kontrakt
        header = ContractHeader(
            contract_id="test",
            version="1.0",
            goal="Test goal",
            scope=["."],
            forbidden=[],
            limits=ContractLimits(max_iterations=1, global_timeout_seconds=300),
            owner="test",
            created_at="2024-01-01T00:00:00Z"  # Stejný čas pro determinismus
        )
        contract = ContractV1(header=header, invariants=[], validation_set=[], success_criteria=[])
        
        # Zaregistrovat 2×
        contract_id1 = registry.register(contract, source="test")
        contract_id2 = registry.register(contract, source="test")
        
        # contract_id musí být stejné
        assert contract_id1 == contract_id2, "Same contract must produce same contract_id"
        
        # Měl by existovat jen jeden soubor
        contracts_dir = work_root / "contracts"
        contract_files = list(contracts_dir.glob("*.json"))
        contract_files = [f for f in contract_files if f.name != "index.json"]
        
        assert len(contract_files) == 1, "Only one contract file must exist"
        assert contract_files[0].name == f"{contract_id1}.json"


def test_registry_index_no_duplicates():
    """Test: Index nemá duplicitu"""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        registry = ContractRegistry(work_root)
        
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
        contract = ContractV1(header=header, invariants=[], validation_set=[], success_criteria=[])
        
        # Zaregistrovat 2×
        contract_id = registry.register(contract, source="test")
        registry.register(contract, source="test")  # Znovu
        
        # Index by měl obsahovat jen jeden záznam
        contracts = registry.list_contracts()
        contract_ids = [c["contract_id"] for c in contracts]
        
        # Počet výskytů contract_id musí být 1
        assert contract_ids.count(contract_id) == 1, "Index must not contain duplicates"

