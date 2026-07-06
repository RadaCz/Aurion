"""
Test: Run Ledger Append-Only

Tento test garantuje, že:
- ledger je JSONL soubor
- append funguje
- validace OK
"""
import pytest
import tempfile
import json
from pathlib import Path
from datetime import datetime

from aurion.work.registry.run_ledger import RunLedger
from aurion.work.registry.ledger_schema import LedgerEntry


def test_ledger_append_entry():
    """Test: Ledger appendne entry"""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        ledger = RunLedger(work_root)
        
        # Vytvořit entry
        entry = LedgerEntry(
            run_id="test_run_001",
            started_at="2024-01-01T00:00:00Z",
            ended_at="2024-01-01T00:01:00Z",
            duration_ms=60000,
            mode="dry",
            contract_id="test_contract_001",
            goal_summary="Test goal",
            verdict="FREEZE",
            validation_summary={"passed": 1, "failed": 0, "skipped": 0},
            diff_summary={"files_changed": 0, "lines_changed": 0}
        )
        
        # Append
        ledger.append(entry)
        
        # Ověřit, že soubor existuje
        ledger_file = work_root / "ledger" / "run_ledger.jsonl"
        assert ledger_file.exists(), "Ledger file must exist"
        
        # Ověřit, že obsah je validní JSONL
        with open(ledger_file, 'r', encoding='utf-8') as f:
            lines = [line.strip() for line in f if line.strip()]
        
        assert len(lines) == 1, "Ledger must contain one entry"
        
        # Ověřit, že řádek je validní JSON
        entry_dict = json.loads(lines[0])
        assert entry_dict["run_id"] == "test_run_001"
        assert entry_dict["verdict"] == "FREEZE"


def test_ledger_append_multiple_entries():
    """Test: Ledger appendne více entries"""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        ledger = RunLedger(work_root)
        
        # Vytvořit 2 entries
        entry1 = LedgerEntry(
            run_id="test_run_001",
            started_at="2024-01-01T00:00:00Z",
            ended_at="2024-01-01T00:01:00Z",
            duration_ms=60000,
            mode="dry",
            contract_id="test_contract_001",
            goal_summary="Test goal 1",
            verdict="FREEZE",
            validation_summary={"passed": 1, "failed": 0, "skipped": 0},
            diff_summary={"files_changed": 0}
        )
        
        entry2 = LedgerEntry(
            run_id="test_run_002",
            started_at="2024-01-01T01:00:00Z",
            ended_at="2024-01-01T01:01:00Z",
            duration_ms=60000,
            mode="dry",
            contract_id="test_contract_002",
            goal_summary="Test goal 2",
            verdict="ROLLBACK",
            validation_summary={"passed": 0, "failed": 1, "skipped": 0},
            diff_summary={"files_changed": 0}
        )
        
        # Append
        ledger.append(entry1)
        ledger.append(entry2)
        
        # Ověřit, že soubor obsahuje 2 řádky
        ledger_file = work_root / "ledger" / "run_ledger.jsonl"
        with open(ledger_file, 'r', encoding='utf-8') as f:
            lines = [line.strip() for line in f if line.strip()]
        
        assert len(lines) == 2, "Ledger must contain two entries"
        
        # Ověřit, že oba řádky jsou validní JSON
        entry1_dict = json.loads(lines[0])
        entry2_dict = json.loads(lines[1])
        
        assert entry1_dict["run_id"] == "test_run_001"
        assert entry2_dict["run_id"] == "test_run_002"


def test_ledger_read_all():
    """Test: Ledger může načíst všechny entries"""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        ledger = RunLedger(work_root)
        
        # Vytvořit a appendnout 2 entries
        entry1 = LedgerEntry(
            run_id="test_run_001",
            started_at="2024-01-01T00:00:00Z",
            ended_at="2024-01-01T00:01:00Z",
            duration_ms=60000,
            mode="dry",
            contract_id="test_contract_001",
            goal_summary="Test goal 1",
            verdict="FREEZE",
            validation_summary={"passed": 1, "failed": 0, "skipped": 0},
            diff_summary={"files_changed": 0}
        )
        
        entry2 = LedgerEntry(
            run_id="test_run_002",
            started_at="2024-01-01T01:00:00Z",
            ended_at="2024-01-01T01:01:00Z",
            duration_ms=60000,
            mode="dry",
            contract_id="test_contract_002",
            goal_summary="Test goal 2",
            verdict="ROLLBACK",
            validation_summary={"passed": 0, "failed": 1, "skipped": 0},
            diff_summary={"files_changed": 0}
        )
        
        ledger.append(entry1)
        ledger.append(entry2)
        
        # Načíst všechny entries
        entries = ledger.read_all()
        
        assert len(entries) == 2, "Must read 2 entries"
        assert entries[0].run_id == "test_run_001"
        assert entries[1].run_id == "test_run_002"

