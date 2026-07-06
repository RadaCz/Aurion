"""
Test: Proof Bundle Creation

Tento test garantuje, že:
- bundle se vytvoří
- všechny soubory existují
- struktura odpovídá specifikaci
"""
import pytest
import tempfile
from pathlib import Path
from datetime import datetime

from aurion.work.proof import ProofPackager
from aurion.work.proof.proof_schema import ProofManifest


def test_proof_bundle_creation():
    """Test: Proof bundle se vytvoří s všemi povinnými soubory"""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        packager = ProofPackager(work_root)
        
        # Vytvořit test data
        run_id = "test_run_001"
        contract = {
            "header": {
                "contract_id": "test_contract_001",
                "version": "1.0",
                "goal": "Test goal",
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
            "contract_id": "test_contract_001",
            "goal_summary": "Test goal",
            "verdict": "FREEZE",
            "validation_summary": {"passed": 1, "failed": 0, "skipped": 0},
            "diff_summary": {"files_changed": 0}
        }
        
        # Vytvořit bundle
        bundle_dir = packager.create_bundle(
            run_id=run_id,
            contract=contract,
            ledger_entry=ledger_entry
        )
        
        # Ověřit, že adresář existuje
        assert bundle_dir.exists(), "Bundle directory must exist"
        assert bundle_dir.name == run_id
        
        # Ověřit povinné soubory
        required_files = ["proof.json", "contract.json", "ledger_entry.json", "checksums.json", "env.json"]
        for filename in required_files:
            file_path = bundle_dir / filename
            assert file_path.exists(), f"Required file {filename} must exist"
        
        # Ověřit adresáře
        assert (bundle_dir / "audit").exists(), "audit/ directory must exist"
        assert (bundle_dir / "diff").exists(), "diff/ directory must exist"
        
        # Ověřit proof.json strukturu
        proof_path = bundle_dir / "proof.json"
        import json
        with open(proof_path, 'r', encoding='utf-8') as f:
            proof_dict = json.load(f)
        
        manifest = ProofManifest.from_dict(proof_dict)
        assert manifest.run_id == run_id
        assert manifest.contract_id == "test_contract_001"
        assert manifest.verdict == "FREEZE"
        assert manifest.bundle_hash is not None


def test_proof_bundle_structure():
    """Test: Struktura bundle odpovídá specifikaci"""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        packager = ProofPackager(work_root)
        
        run_id = "test_run_002"
        contract = {
            "header": {
                "contract_id": "test_contract_002",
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
            "contract_id": "test_contract_002",
            "goal_summary": "Test",
            "verdict": "ROLLBACK",
            "validation_summary": {"passed": 0, "failed": 1, "skipped": 0},
            "diff_summary": {"files_changed": 0}
        }
        
        bundle_dir = packager.create_bundle(
            run_id=run_id,
            contract=contract,
            ledger_entry=ledger_entry,
            diff_summary={"files_changed": 5, "lines_changed": 100},
            environment={"os": "test", "python": "3.10"}
        )
        
        # Ověřit strukturu
        assert (bundle_dir / "proof.json").exists()
        assert (bundle_dir / "contract.json").exists()
        assert (bundle_dir / "ledger_entry.json").exists()
        assert (bundle_dir / "checksums.json").exists()
        assert (bundle_dir / "env.json").exists()
        assert (bundle_dir / "audit").is_dir()
        assert (bundle_dir / "diff").is_dir()
        assert (bundle_dir / "diff" / "summary.json").exists()

