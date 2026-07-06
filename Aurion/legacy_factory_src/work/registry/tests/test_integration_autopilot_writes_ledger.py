"""
Test: Integration - Autopilot Writes to Registry + Ledger

Tento test garantuje, že:
- Autopilot ukládá kontrakty do registry
- Autopilot zapisuje do ledgeru
- Ledger obsahuje entry s contract_id a verdictem
"""
import pytest
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

from aurion.extensions.autopilot import Autopilot
from aurion.core.aurion_core import AurionCore, Verdict, CoreDecision
from aurion.work.registry import ContractRegistry, RunLedger


def test_autopilot_registers_contract():
    """Test: Autopilot registruje kontrakt do registry"""
    with tempfile.TemporaryDirectory() as tmpdir:
        project_root = Path(tmpdir)
        
        # Vytvořit mock Core
        mock_core = MagicMock(spec=AurionCore)
        mock_core.state_machines = {}
        
        # Vytvořit decision
        decision = CoreDecision(
            decision_id="test_decision",
            verdict=Verdict.FREEZE,
            contract_id="test_contract",
            validation_results=[],
            reasoning="Test",
            timestamp="2024-01-01T00:00:00Z"
        )
        
        mock_core.evaluate_contract.return_value = decision
        
        # Vytvořit Autopilot
        autopilot = Autopilot(project_root=project_root, core=mock_core)
        autopilot.start(goal="Test goal")
        
        # Provede krok
        autopilot.step()
        
        # Ověřit, že kontrakt byl zaregistrován
        work_root = project_root / "work"
        registry = ContractRegistry(work_root)
        contracts = registry.list_contracts()
        
        assert len(contracts) > 0, "Registry must contain at least one contract"
        
        # Najít kontrakt v registry
        found = next((c for c in contracts if c["source"] == "autopilot"), None)
        assert found is not None, "Contract must be registered with source 'autopilot'"


def test_autopilot_writes_ledger_entry():
    """Test: Autopilot zapisuje entry do ledgeru"""
    with tempfile.TemporaryDirectory() as tmpdir:
        project_root = Path(tmpdir)
        
        # Vytvořit mock Core
        mock_core = MagicMock(spec=AurionCore)
        mock_core.state_machines = {}
        
        # Vytvořit decision
        decision = CoreDecision(
            decision_id="test_decision",
            verdict=Verdict.FREEZE,
            contract_id="test_contract",
            validation_results=[],
            reasoning="Test",
            timestamp="2024-01-01T00:00:00Z"
        )
        
        mock_core.evaluate_contract.return_value = decision
        
        # Vytvořit Autopilot
        autopilot = Autopilot(project_root=project_root, core=mock_core)
        autopilot.start(goal="Test goal")
        
        # Provede krok
        autopilot.step()
        
        # Ověřit, že ledger obsahuje entry
        work_root = project_root / "work"
        ledger = RunLedger(work_root)
        entries = ledger.read_all()
        
        assert len(entries) > 0, "Ledger must contain at least one entry"
        
        # Najít entry pro tento run
        found = next((e for e in entries if e.run_id == autopilot.state.run_id), None)
        assert found is not None, "Ledger must contain entry for this run"
        assert found.contract_id is not None, "Entry must have contract_id"
        assert found.verdict == "FREEZE", "Entry must have verdict"
        assert found.mode == "autopilot", "Entry must have mode 'autopilot'"


def test_autopilot_ledger_entry_has_contract_id():
    """Test: Ledger entry obsahuje contract_id, který existuje v registry"""
    with tempfile.TemporaryDirectory() as tmpdir:
        project_root = Path(tmpdir)
        
        # Vytvořit mock Core
        mock_core = MagicMock(spec=AurionCore)
        mock_core.state_machines = {}
        
        # Vytvořit decision
        decision = CoreDecision(
            decision_id="test_decision",
            verdict=Verdict.ROLLBACK,
            contract_id="test_contract",
            validation_results=[],
            reasoning="Test",
            timestamp="2024-01-01T00:00:00Z"
        )
        
        mock_core.evaluate_contract.return_value = decision
        
        # Vytvořit Autopilot
        autopilot = Autopilot(project_root=project_root, core=mock_core)
        autopilot.start(goal="Test goal")
        
        # Provede krok
        autopilot.step()
        
        # Ověřit, že contract_id v ledgeru existuje v registry
        work_root = project_root / "work"
        ledger = RunLedger(work_root)
        registry = ContractRegistry(work_root)
        
        entries = ledger.read_all()
        assert len(entries) > 0, "Ledger must contain entries"
        
        entry = entries[0]
        contract = registry.get(entry.contract_id)
        
        assert contract is not None, f"Contract {entry.contract_id} must exist in registry"

