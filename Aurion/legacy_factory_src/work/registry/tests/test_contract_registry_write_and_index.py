"""
Test: Contract Registry Write + Index

Tento test garantuje, že:
- kontrakt se uloží do souboru
- soubor existuje
- index obsahuje kontrakt
"""
import pytest
import tempfile
from pathlib import Path
from datetime import datetime

from aurion.core.contract_format import ContractV1, ContractHeader, ContractLimits
from aurion.work.registry.contract_registry import ContractRegistry


def test_registry_saves_contract():
    """Test: Registry uloží kontrakt do souboru"""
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
            created_at=datetime.now().isoformat() + "Z"
        )
        contract = ContractV1(header=header, invariants=[], validation_set=[], success_criteria=[])
        
        # Zaregistrovat
        contract_id = registry.register(contract, source="test")
        
        # Ověřit, že soubor existuje
        contract_file = work_root / "contracts" / f"{contract_id}.json"
        assert contract_file.exists(), "Contract file must exist"
        
        # Ověřit, že obsah je validní JSON
        import json
        with open(contract_file, 'r', encoding='utf-8') as f:
            contract_dict = json.load(f)
        assert "header" in contract_dict
        assert contract_dict["header"]["goal"] == "Test goal"


def test_registry_updates_index():
    """Test: Registry aktualizuje index"""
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
            created_at=datetime.now().isoformat() + "Z"
        )
        contract = ContractV1(header=header, invariants=[], validation_set=[], success_criteria=[])
        
        # Zaregistrovat
        contract_id = registry.register(contract, source="test")
        
        # Ověřit, že index existuje
        index_file = work_root / "contracts" / "index.json"
        assert index_file.exists(), "Index file must exist"
        
        # Ověřit, že index obsahuje kontrakt
        contracts = registry.list_contracts()
        assert len(contracts) > 0, "Index must contain at least one contract"
        
        # Najít náš kontrakt v indexu
        found = next((c for c in contracts if c["contract_id"] == contract_id), None)
        assert found is not None, "Contract must be in index"
        assert found["goal"] == "Test goal"
        assert found["source"] == "test"


def test_registry_can_load_contract():
    """Test: Registry může načíst kontrakt"""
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
            created_at=datetime.now().isoformat() + "Z"
        )
        contract = ContractV1(header=header, invariants=[], validation_set=[], success_criteria=[])
        
        # Zaregistrovat
        contract_id = registry.register(contract, source="test")
        
        # Načíst kontrakt
        loaded = registry.get(contract_id)
        
        assert loaded is not None, "Contract must be loadable"
        assert loaded.header.goal == "Test goal"
        assert loaded.header.contract_id == "test"

