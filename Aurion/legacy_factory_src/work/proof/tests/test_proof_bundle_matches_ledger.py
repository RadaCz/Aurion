"""
Test: Proof Bundle Matches Ledger

Tento test garantuje, že:
- ledger entry hash == proof.json reference
- vazba na ledger je nezlomitelná
"""
import pytest
import tempfile
from pathlib import Path
from datetime import datetime

from aurion.work.proof import ProofPackager, ProofValidator
from aurion.work.registry import RunLedger, LedgerEntry


def test_proof_bundle_ledger_entry_hash_matches():
    """Test: Ledger entry hash v proof.json odpovídá skutečné ledger entry"""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        packager = ProofPackager(work_root)
        validator = ProofValidator(work_root)
        ledger = RunLedger(work_root)
        
        run_id = "test_run_ledger_match"
        contract = {
            "header": {
                "contract_id": "test_contract_ledger",
                "version": "1.0",
                "goal": "Test",
                "scope": ["."],
                "forbidden": [],
                "limits": {"max_iterations": 1, "global_timeout_seconds": 300},
                "owner": "test",
                "created_at": datetime.now().isoformat() + "Z"
            },
            "invariants": [],
            "validation_set": [],
            "success_criteria": []
        }
        
        # Vytvořit ledger entry
        ledger_entry_obj = LedgerEntry(
            run_id=run_id,
            started_at="2024-01-01T00:00:00Z",
            ended_at="2024-01-01T00:01:00Z",
            duration_ms=60000,
            mode="test",
            contract_id="test_contract_ledger",
            goal_summary="Test",
            verdict="FREEZE",
            validation_summary={"passed": 1, "failed": 0, "skipped": 0},
            diff_summary={"files_changed": 0}
        )
        
        # Append do ledgeru
        ledger.append(ledger_entry_obj)
        
        # Vytvořit bundle s ledger entry
        ledger_entry_dict = ledger_entry_obj.to_dict()
        bundle_dir = packager.create_bundle(
            run_id=run_id,
            contract=contract,
            ledger_entry=ledger_entry_dict
        )
        
        # Validovat bundle
        is_valid, errors = validator.validate_bundle(run_id)
        assert is_valid, f"Bundle should be valid: {errors}"
        
        # Ověřit, že ledger_entry.json odpovídá ledger entry
        import json
        ledger_entry_path = bundle_dir / "ledger_entry.json"
        with open(ledger_entry_path, 'r', encoding='utf-8') as f:
            bundle_ledger_entry = json.load(f)
        
        # Porovnat klíčová pole
        assert bundle_ledger_entry["run_id"] == run_id
        assert bundle_ledger_entry["contract_id"] == "test_contract_ledger"
        assert bundle_ledger_entry["verdict"] == "FREEZE"
        
        # Ověřit hash v proof.json
        proof_path = bundle_dir / "proof.json"
        with open(proof_path, 'r', encoding='utf-8') as f:
            proof_dict = json.load(f)
        
        # Vypočítat hash ledger_entry.json
        from aurion.work.proof.hash_utils import hash_file
        ledger_entry_hash = hash_file(ledger_entry_path)
        
        # Hash v proof.json musí odpovídat
        assert proof_dict["ledger_entry_hash"] == ledger_entry_hash


def test_proof_bundle_validates_against_ledger():
    """Test: Validator ověří vazbu na ledger"""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        packager = ProofPackager(work_root)
        validator = ProofValidator(work_root)
        
        run_id = "test_run_ledger_validation"
        contract = {
            "header": {
                "contract_id": "test_contract_validation",
                "version": "1.0",
                "goal": "Test",
                "scope": ["."],
                "forbidden": [],
                "limits": {"max_iterations": 1, "global_timeout_seconds": 300},
                "owner": "test",
                "created_at": datetime.now().isoformat() + "Z"
            },
            "invariants": [],
            "validation_set": [],
            "success_criteria": []
        }
        
        ledger_entry = {
            "run_id": run_id,
            "started_at": "2024-01-01T00:00:00Z",
            "ended_at": "2024-01-01T00:01:00Z",
            "duration_ms": 60000,
            "mode": "test",
            "contract_id": "test_contract_validation",
            "goal_summary": "Test",
            "verdict": "ROLLBACK",
            "validation_summary": {"passed": 0, "failed": 1, "skipped": 0},
            "diff_summary": {"files_changed": 0}
        }
        
        # Vytvořit bundle
        bundle_dir = packager.create_bundle(
            run_id=run_id,
            contract=contract,
            ledger_entry=ledger_entry
        )
        
        # Validovat bundle
        is_valid, errors = validator.validate_bundle(run_id)
        assert is_valid, f"Bundle should be valid: {errors}"
        
        # Ověřit, že ledger_entry_hash je správný
        import json
        proof_path = bundle_dir / "proof.json"
        with open(proof_path, 'r', encoding='utf-8') as f:
            proof_dict = json.load(f)
        
        ledger_entry_path = bundle_dir / "ledger_entry.json"
        from aurion.work.proof.hash_utils import hash_file
        expected_hash = hash_file(ledger_entry_path)
        
        assert proof_dict["ledger_entry_hash"] == expected_hash

