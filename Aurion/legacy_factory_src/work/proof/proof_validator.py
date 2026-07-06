"""
Proof Validator — Validace proof bundles

Ověřuje integritu a konzistenci proof bundles.
"""
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional

import hashlib
from aurion.work.proof.proof_schema import ProofManifest
from aurion.work.proof.hash_utils import hash_file, hash_directory, compute_bundle_hash

logger = logging.getLogger(__name__)


class ProofValidator:
    """
    Proof Validator - ověřuje integritu proof bundles.
    
    Kontroly:
    - Existence všech povinných souborů
    - Hash chain integrity
    - Vazba na ledger
    - Vazba na contract registry
    """
    
    def __init__(self, work_root: Path):
        """
        Args:
            work_root: Root adresář pro work/
        """
        self.work_root = Path(work_root).resolve()
        self.proofs_dir = self.work_root / "proofs"
    
    def validate_bundle(self, run_id: str, registry_root: Optional[Path] = None) -> tuple[bool, List[str]]:
        """
        Validovat proof bundle.
        
        Args:
            run_id: ID běhu
            registry_root: Root pro contract registry (pro kontrolu existence contract_id)
            
        Returns:
            (is_valid, list_of_errors)
        """
        errors = []
        bundle_dir = self.proofs_dir / run_id
        
        if not bundle_dir.exists():
            return False, [f"Proof bundle does not exist: {bundle_dir}"]
        
        # 1. Ověřit existenci povinných souborů
        required_files = ["proof.json", "contract.json", "ledger_entry.json", "checksums.json"]
        for filename in required_files:
            file_path = bundle_dir / filename
            if not file_path.exists():
                errors.append(f"Missing required file: {filename}")
        
        if errors:
            return False, errors
        
        # 2. Načíst a validovat proof.json
        proof_path = bundle_dir / "proof.json"
        try:
            with open(proof_path, 'r', encoding='utf-8') as f:
                proof_dict = json.load(f)
            manifest = ProofManifest.from_dict(proof_dict)
            
            is_valid, manifest_errors = manifest.validate()
            if not is_valid:
                errors.extend([f"proof.json: {e}" for e in manifest_errors])
        except Exception as e:
            errors.append(f"Failed to load proof.json: {e}")
            return False, errors
        
        # 3. Ověřit hash chain
        # 3.1. Ověřit contract_hash
        contract_path = bundle_dir / "contract.json"
        contract_hash = hash_file(contract_path)
        if contract_hash != manifest.contract_hash:
            errors.append(f"contract_hash mismatch: expected {manifest.contract_hash}, got {contract_hash}")
        
        # 3.2. Ověřit ledger_entry_hash
        ledger_entry_path = bundle_dir / "ledger_entry.json"
        ledger_entry_hash = hash_file(ledger_entry_path)
        if ledger_entry_hash != manifest.ledger_entry_hash:
            errors.append(f"ledger_entry_hash mismatch: expected {manifest.ledger_entry_hash}, got {ledger_entry_hash}")
        
        # 3.3. Ověřit diff_hash
        diff_dir = bundle_dir / "diff"
        if diff_dir.exists() and (diff_dir / "summary.json").exists():
            diff_path = diff_dir / "summary.json"
            diff_hash = hash_file(diff_path)
            if diff_hash != manifest.diff_hash:
                errors.append(f"diff_hash mismatch: expected {manifest.diff_hash}, got {diff_hash}")
        else:
            # Prázdný diff
            empty_hash = hashlib.sha256(b'').hexdigest()
            if manifest.diff_hash != empty_hash:
                errors.append(f"diff_hash mismatch: expected empty hash, got {manifest.diff_hash}")
        
        # 3.4. Ověřit environment_hash
        env_path = bundle_dir / "env.json"
        if env_path.exists():
            environment_hash = hash_file(env_path)
            if environment_hash != manifest.environment_hash:
                errors.append(f"environment_hash mismatch: expected {manifest.environment_hash}, got {environment_hash}")
        
        # 3.5. Ověřit checksums.json
        checksums_path = bundle_dir / "checksums.json"
        try:
            with open(checksums_path, 'r', encoding='utf-8') as f:
                checksums = json.load(f)
            
            # Ověřit, že všechny soubory mají správný hash
            for filename, expected_hash in checksums.items():
                file_path = bundle_dir / filename
                if file_path.exists():
                    actual_hash = hash_file(file_path)
                    if actual_hash != expected_hash:
                        errors.append(f"File {filename} hash mismatch: expected {expected_hash}, got {actual_hash}")
                else:
                    errors.append(f"File {filename} missing but in checksums.json")
        except Exception as e:
            errors.append(f"Failed to validate checksums.json: {e}")
        
        # 3.6. Ověřit bundle_hash
        # bundle_hash se počítá ze všech souborů kromě proof.json a checksums.json
        file_hashes = hash_directory(bundle_dir, exclude={'checksums.json', 'proof.json'})
        computed_bundle_hash = compute_bundle_hash(file_hashes)
        if computed_bundle_hash != manifest.bundle_hash:
            errors.append(f"bundle_hash mismatch: expected {manifest.bundle_hash}, got {computed_bundle_hash}")
        
        # 4. Ověřit vazbu na contract registry
        if registry_root:
            contracts_dir = registry_root / "contracts"
            contract_file = contracts_dir / f"{manifest.contract_id}.json"
            if not contract_file.exists():
                errors.append(f"Contract {manifest.contract_id} not found in registry")
        
        # 5. Ověřit vazbu na ledger (ledger_entry.json musí odpovídat ledger entry)
        # Toto je ověřeno přes ledger_entry_hash v manifestu
        
        return len(errors) == 0, errors

