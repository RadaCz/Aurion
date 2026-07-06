"""
Test: Proof Bundle Survives Missing Optional Parts

Tento test garantuje, že:
- chybí audit nebo diff → bundle stále validní (pokud je dovoleno)
- odolnost vůči chybějícím volitelným částem
"""
import pytest
import tempfile
from pathlib import Path
from datetime import datetime

from aurion.work.proof import ProofPackager, ProofValidator


def test_proof_bundle_without_audit():
    """Test: Bundle bez audit souborů je stále validní"""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        packager = ProofPackager(work_root)
        validator = ProofValidator(work_root)
        
        run_id = "test_run_no_audit"
        contract = {
            "header": {
                "contract_id": "test_contract_no_audit",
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
            "contract_id": "test_contract_no_audit",
            "goal_summary": "Test",
            "verdict": "FREEZE",
            "validation_summary": {"passed": 1, "failed": 0, "skipped": 0},
            "diff_summary": {"files_changed": 0}
        }
        
        # Vytvořit bundle bez audit_paths
        bundle_dir = packager.create_bundle(
            run_id=run_id,
            contract=contract,
            ledger_entry=ledger_entry,
            audit_paths=None  # Žádné audit soubory
        )
        
        # Ověřit, že audit/ adresář existuje (i když je prázdný)
        assert (bundle_dir / "audit").exists()
        
        # Validovat bundle (mělo by projít)
        is_valid, errors = validator.validate_bundle(run_id)
        assert is_valid, f"Bundle without audit should be valid: {errors}"


def test_proof_bundle_without_diff():
    """Test: Bundle bez diff summary je stále validní"""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        packager = ProofPackager(work_root)
        validator = ProofValidator(work_root)
        
        run_id = "test_run_no_diff"
        contract = {
            "header": {
                "contract_id": "test_contract_no_diff",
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
            "contract_id": "test_contract_no_diff",
            "goal_summary": "Test",
            "verdict": "FREEZE",
            "validation_summary": {"passed": 1, "failed": 0, "skipped": 0},
            "diff_summary": {"files_changed": 0}
        }
        
        # Vytvořit bundle bez diff_summary
        bundle_dir = packager.create_bundle(
            run_id=run_id,
            contract=contract,
            ledger_entry=ledger_entry,
            diff_summary=None  # Žádný diff
        )
        
        # Ověřit, že diff/ adresář existuje
        assert (bundle_dir / "diff").exists()
        
        # Validovat bundle (mělo by projít)
        is_valid, errors = validator.validate_bundle(run_id)
        assert is_valid, f"Bundle without diff should be valid: {errors}"


def test_proof_bundle_without_environment():
    """Test: Bundle bez environment je stále validní"""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        packager = ProofPackager(work_root)
        validator = ProofValidator(work_root)
        
        run_id = "test_run_no_env"
        contract = {
            "header": {
                "contract_id": "test_contract_no_env",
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
            "contract_id": "test_contract_no_env",
            "goal_summary": "Test",
            "verdict": "FREEZE",
            "validation_summary": {"passed": 1, "failed": 0, "skipped": 0},
            "diff_summary": {"files_changed": 0}
        }
        
        # Vytvořit bundle bez environment
        bundle_dir = packager.create_bundle(
            run_id=run_id,
            contract=contract,
            ledger_entry=ledger_entry,
            environment=None  # Žádný environment
        )
        
        # Ověřit, že env.json existuje (i když je prázdný)
        assert (bundle_dir / "env.json").exists()
        
        # Validovat bundle (mělo by projít)
        is_valid, errors = validator.validate_bundle(run_id)
        assert is_valid, f"Bundle without environment should be valid: {errors}"

