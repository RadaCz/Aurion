"""
Proof Packager — Vytváření forenzních balíčků

Každý běh Aurionu vytvoří jeden proof bundle (read-only, immutable, verifiable).
"""
import hashlib
import json
import logging
import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, List

from aurion.work.proof.proof_schema import ProofManifest
from aurion.work.proof.hash_utils import (
    hash_json, hash_file, hash_directory, compute_bundle_hash,
    canonical_json_dumps
)

logger = logging.getLogger(__name__)


class ProofPackager:
    """
    Proof Packager - vytváří forenzní balíčky z běhů.
    
    Vlastnosti:
    - Read-only po vytvoření
    - Immutable
    - Verifiable (hash chain)
    """
    
    def __init__(self, work_root: Path):
        """
        Args:
            work_root: Root adresář pro work/ (např. project_root / "work")
        """
        self.work_root = Path(work_root).resolve()
        self.proofs_dir = self.work_root / "proofs"
        self.proofs_dir.mkdir(parents=True, exist_ok=True)
    
    def create_bundle(
        self,
        run_id: str,
        contract: Dict[str, Any],
        ledger_entry: Dict[str, Any],
        audit_paths: Optional[List[Path]] = None,
        diff_summary: Optional[Dict[str, Any]] = None,
        environment: Optional[Dict[str, Any]] = None,
        started_at: Optional[str] = None,
        ended_at: Optional[str] = None,
        duration_ms: Optional[int] = None,
        verdict: Optional[str] = None
    ) -> Path:
        """
        Vytvořit proof bundle pro běh.
        
        Args:
            run_id: ID běhu
            contract: Contract dictionary
            ledger_entry: Ledger entry dictionary
            audit_paths: List of audit file paths (optional)
            diff_summary: Diff summary dictionary (optional)
            environment: Environment snapshot (optional)
            started_at: Start time (ISO format)
            ended_at: End time (ISO format)
            duration_ms: Duration in milliseconds
            verdict: Verdict (FREEZE/ROLLBACK/INCONCLUSIVE/CONTINUE_ALLOWED)
            
        Returns:
            Path to proof bundle directory
        """
        # Vytvořit adresář pro bundle
        bundle_dir = self.proofs_dir / run_id
        bundle_dir.mkdir(parents=True, exist_ok=True)
        
        # 1. Uložit contract.json
        contract_path = bundle_dir / "contract.json"
        with open(contract_path, 'w', encoding='utf-8') as f:
            json.dump(contract, f, indent=2, ensure_ascii=False)
        contract_hash = hash_file(contract_path)
        
        # 2. Uložit ledger_entry.json
        ledger_entry_path = bundle_dir / "ledger_entry.json"
        with open(ledger_entry_path, 'w', encoding='utf-8') as f:
            json.dump(ledger_entry, f, indent=2, ensure_ascii=False)
        ledger_entry_hash = hash_file(ledger_entry_path)
        
        # 3. Vytvořit audit/ adresář (kopírovat audit soubory)
        audit_dir = bundle_dir / "audit"
        audit_dir.mkdir(exist_ok=True)
        if audit_paths:
            for audit_path in audit_paths:
                if audit_path and Path(audit_path).exists():
                    dest_path = audit_dir / Path(audit_path).name
                    shutil.copy2(audit_path, dest_path)
        
        # 4. Vytvořit diff/ adresář
        diff_dir = bundle_dir / "diff"
        diff_dir.mkdir(exist_ok=True)
        diff_hash = ""
        if diff_summary:
            diff_path = diff_dir / "summary.json"
            with open(diff_path, 'w', encoding='utf-8') as f:
                json.dump(diff_summary, f, indent=2, ensure_ascii=False)
            diff_hash = hash_file(diff_path)
        else:
            # Prázdný diff hash
            diff_hash = hashlib.sha256(b'').hexdigest()
        
        # 5. Uložit env.json
        env_path = bundle_dir / "env.json"
        if environment:
            with open(env_path, 'w', encoding='utf-8') as f:
                json.dump(environment, f, indent=2, ensure_ascii=False)
        else:
            # Prázdný environment
            with open(env_path, 'w', encoding='utf-8') as f:
                json.dump({}, f)
        environment_hash = hash_file(env_path)
        
        # 6. Vytvořit proof.json manifest (před výpočtem bundle_hash)
        contract_id = contract.get("header", {}).get("contract_id", "")
        if not verdict:
            verdict = ledger_entry.get("verdict", "INCONCLUSIVE")
        if not started_at:
            started_at = ledger_entry.get("started_at", datetime.now().isoformat() + "Z")
        if not ended_at:
            ended_at = ledger_entry.get("ended_at", datetime.now().isoformat() + "Z")
        if duration_ms is None:
            duration_ms = ledger_entry.get("duration_ms", 0)
        
        # Vytvořit manifest s dočasným bundle_hash (bude aktualizován)
        manifest = ProofManifest(
            proof_version="1.0",
            run_id=run_id,
            contract_id=contract_id,
            verdict=verdict,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=duration_ms,
            ledger_entry_hash=ledger_entry_hash,
            contract_hash=contract_hash,
            diff_hash=diff_hash,
            environment_hash=environment_hash,
            bundle_hash="",  # Dočasně prázdný, bude aktualizován
            schema_version="1.0"
        )
        
        # 7. Vypočítat hashe všech souborů (bez proof.json a checksums.json)
        # bundle_hash se počítá ze všech souborů kromě proof.json a checksums.json
        file_hashes = hash_directory(bundle_dir, exclude={'checksums.json', 'proof.json'})
        
        # 8. Vypočítat bundle_hash
        bundle_hash = compute_bundle_hash(file_hashes)
        
        # 9. Aktualizovat manifest s bundle_hash
        manifest.bundle_hash = bundle_hash
        
        # 10. Uložit proof.json s bundle_hash
        proof_path = bundle_dir / "proof.json"
        with open(proof_path, 'w', encoding='utf-8') as f:
            json.dump(manifest.to_dict(), f, indent=2, ensure_ascii=False)
        
        # 11. Vytvořit checksums.json (včetně proof.json)
        file_hashes['proof.json'] = hash_file(proof_path)
        checksums_path = bundle_dir / "checksums.json"
        with open(checksums_path, 'w', encoding='utf-8') as f:
            json.dump(file_hashes, f, indent=2, ensure_ascii=False, sort_keys=True)
        
        # 10. Nastavit read-only (best effort, cross-platform)
        self._make_read_only(bundle_dir)
        
        logger.info(f"Created proof bundle: {bundle_dir} (bundle_hash: {bundle_hash[:16]}...)")
        
        return bundle_dir
    
    def _make_read_only(self, bundle_dir: Path) -> None:
        """
        Nastavit soubory na read-only (best effort, cross-platform).
        
        Args:
            bundle_dir: Path to bundle directory
        """
        import os
        import stat
        
        try:
            for file_path in bundle_dir.rglob('*'):
                if file_path.is_file():
                    # Odebrat write permission
                    current_mode = file_path.stat().st_mode
                    new_mode = current_mode & ~stat.S_IWRITE
                    os.chmod(file_path, new_mode)
        except Exception as e:
            logger.warning(f"Failed to set read-only mode: {e}")
            # Pokračovat - read-only je best effort

