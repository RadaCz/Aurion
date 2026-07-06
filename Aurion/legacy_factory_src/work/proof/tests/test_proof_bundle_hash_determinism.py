"""
Test: Proof Bundle Hash Determinism

Tento test garantuje, že:
- stejný vstup → stejný bundle_hash
- determinismus hashů
"""
import pytest
import tempfile
from pathlib import Path
from datetime import datetime

from aurion.work.proof import ProofPackager


def test_proof_bundle_hash_determinism():
    """Test: Stejný vstup → stejný bundle_hash"""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        packager = ProofPackager(work_root)
        
        run_id = "test_run_determinism"
        contract = {
            "header": {
                "contract_id": "test_contract_determinism",
                "version": "1.0",
                "goal": "Test goal",
                "scope": ["."],
                "forbidden": [],
                "limits": {"max_iterations": 1, "global_timeout_seconds": 300},
                "owner": "test",
                "created_at": "2024-01-01T00:00:00Z"  # Fixní čas pro determinismus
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
            "contract_id": "test_contract_determinism",
            "goal_summary": "Test goal",
            "verdict": "FREEZE",
            "validation_summary": {"passed": 1, "failed": 0, "skipped": 0},
            "diff_summary": {"files_changed": 0}
        }
        
        # Vytvořit bundle 1
        bundle_dir1 = packager.create_bundle(
            run_id=run_id + "_1",
            contract=contract,
            ledger_entry=ledger_entry
        )
        
        # Vytvořit bundle 2 (stejný vstup)
        bundle_dir2 = packager.create_bundle(
            run_id=run_id + "_2",
            contract=contract,
            ledger_entry=ledger_entry
        )
        
        # Načíst bundle_hash z obou
        import json
        proof_path1 = bundle_dir1 / "proof.json"
        proof_path2 = bundle_dir2 / "proof.json"
        
        with open(proof_path1, 'r', encoding='utf-8') as f:
            proof1 = json.load(f)
        
        with open(proof_path2, 'r', encoding='utf-8') as f:
            proof2 = json.load(f)
        
        # bundle_hash musí být stejný
        assert proof1["bundle_hash"] == proof2["bundle_hash"], "Same input must produce same bundle_hash"
        
        # contract_hash musí být stejný
        assert proof1["contract_hash"] == proof2["contract_hash"], "Same contract must produce same contract_hash"
        
        # ledger_entry_hash musí být stejný
        assert proof1["ledger_entry_hash"] == proof2["ledger_entry_hash"], "Same ledger entry must produce same ledger_entry_hash"


def test_proof_bundle_hash_changes_with_input():
    """Test: Změna vstupu → jiný bundle_hash"""
    with tempfile.TemporaryDirectory() as tmpdir:
        work_root = Path(tmpdir) / "work"
        packager = ProofPackager(work_root)
        
        run_id = "test_run_hash_change"
        
        # Kontrakt 1
        contract1 = {
            "header": {
                "contract_id": "test_contract_1",
                "version": "1.0",
                "goal": "Test goal 1",
                "scope": ["."],
                "forbidden": [],
                "limits": {"max_iterations": 1, "global_timeout_seconds": 300},
                "owner": "test",
                "created_at": "2024-01-01T00:00:00Z"
            },
            "invariants": [],
            "validation_set": [],
            "success_criteria": []
        }
        
        # Kontrakt 2 (jiný goal)
        contract2 = {
            "header": {
                "contract_id": "test_contract_2",
                "version": "1.0",
                "goal": "Test goal 2",  # Jiný goal
                "scope": ["."],
                "forbidden": [],
                "limits": {"max_iterations": 1, "global_timeout_seconds": 300},
                "owner": "test",
                "created_at": "2024-01-01T00:00:00Z"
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
            "contract_id": "test_contract",
            "goal_summary": "Test",
            "verdict": "FREEZE",
            "validation_summary": {"passed": 1, "failed": 0, "skipped": 0},
            "diff_summary": {"files_changed": 0}
        }
        
        # Vytvořit bundle 1
        bundle_dir1 = packager.create_bundle(
            run_id=run_id + "_1",
            contract=contract1,
            ledger_entry=ledger_entry
        )
        
        # Vytvořit bundle 2 (jiný kontrakt)
        bundle_dir2 = packager.create_bundle(
            run_id=run_id + "_2",
            contract=contract2,
            ledger_entry=ledger_entry
        )
        
        # Načíst bundle_hash z obou
        import json
        proof_path1 = bundle_dir1 / "proof.json"
        proof_path2 = bundle_dir2 / "proof.json"
        
        with open(proof_path1, 'r', encoding='utf-8') as f:
            proof1 = json.load(f)
        
        with open(proof_path2, 'r', encoding='utf-8') as f:
            proof2 = json.load(f)
        
        # bundle_hash musí být různé
        assert proof1["bundle_hash"] != proof2["bundle_hash"], "Different input must produce different bundle_hash"
        
        # contract_hash musí být různé
        assert proof1["contract_hash"] != proof2["contract_hash"], "Different contract must produce different contract_hash"

