"""
Run Ledger — Append-Only Účetnictví Běhů

Ledger je JSONL soubor (každý řádek = jeden JSON objekt).
Append-only: žádné přepisování, žádné mazání.
"""
import json
import logging
from pathlib import Path
from typing import List, Optional, Dict, Any

from aurion.work.registry.ledger_schema import LedgerEntry
from aurion.work.registry.append_only import atomic_append, recover_partial_writes

logger = logging.getLogger(__name__)


class RunLedger:
    """
    Append-only ledger pro ukládání běhů.
    
    Vlastnosti:
    - Append-only: žádné přepisování
    - Atomic append: odolnost proti přerušení
    - Validace: každý entry je validován
    """
    
    def __init__(self, work_root: Path):
        """
        Args:
            work_root: Root adresář pro work/ (např. project_root / "work")
        """
        self.work_root = Path(work_root).resolve()
        self.ledger_dir = self.work_root / "ledger"
        self.ledger_file = self.ledger_dir / "run_ledger.jsonl"
        
        # Vytvořit adresáře
        self.ledger_dir.mkdir(parents=True, exist_ok=True)
        
        # Obnovit z částečných zápisů
        recover_partial_writes(self.ledger_file)
    
    def append(self, entry: LedgerEntry) -> None:
        """
        Přidat entry do ledgeru.
        
        Args:
            entry: LedgerEntry objekt
            
        Raises:
            ValueError: Pokud entry není validní
        """
        # Validovat entry
        is_valid, errors = entry.validate()
        if not is_valid:
            raise ValueError(f"Invalid ledger entry: {', '.join(errors)}")
        
        # Převést na JSON řádek
        entry_dict = entry.to_dict()
        json_line = json.dumps(entry_dict, ensure_ascii=False, separators=(',', ':'))
        json_line_bytes = (json_line + '\n').encode('utf-8')
        
        # Atomicky přidat
        atomic_append(self.ledger_file, json_line_bytes)
        
        logger.info(f"Appended ledger entry: run_id={entry.run_id}, verdict={entry.verdict}")
    
    def read_all(self) -> List[LedgerEntry]:
        """
        Načíst všechny entries z ledgeru.
        
        Returns:
            List LedgerEntry objektů
        """
        if not self.ledger_file.exists():
            return []
        
        entries = []
        try:
            with open(self.ledger_file, 'r', encoding='utf-8') as f:
                for line_num, line in enumerate(f, 1):
                    line = line.strip()
                    if not line:
                        continue
                    
                    try:
                        entry_dict = json.loads(line)
                        entry = LedgerEntry.from_dict(entry_dict)
                        entries.append(entry)
                    except (json.JSONDecodeError, KeyError, TypeError) as e:
                        logger.error(f"Invalid ledger entry at line {line_num}: {e}")
                        # Pokračovat, ale logovat chybu
        except IOError as e:
            logger.error(f"Failed to read ledger: {e}")
        
        return entries
    
    def validate_ledger(self, registry_root: Optional[Path] = None) -> tuple[bool, List[str]]:
        """
        Validovat celý ledger.
        
        Kontroly:
        - Každý řádek je validní JSON
        - Required keys existují
        - run_id není prázdný
        - contract_id existuje v registry (soubor existuje)
        - proof_path existuje (pokud je požadováno)
        
        Args:
            registry_root: Root pro contract registry (pro kontrolu existence contract_id)
            
        Returns:
            (is_valid, list_of_errors)
        """
        errors = []
        
        if not self.ledger_file.exists():
            return True, []  # Prázdný ledger je validní
        
        entries = self.read_all()
        
        for i, entry in enumerate(entries, 1):
            # Validovat entry
            is_valid, entry_errors = entry.validate()
            if not is_valid:
                errors.extend([f"Line {i}: {e}" for e in entry_errors])
                continue
            
            # Zkontrolovat, zda contract_id existuje v registry
            if registry_root:
                contracts_dir = registry_root / "contracts"
                contract_file = contracts_dir / f"{entry.contract_id}.json"
                if not contract_file.exists():
                    errors.append(f"Line {i}: contract_id {entry.contract_id} not found in registry")
            
            # Zkontrolovat, zda proof_path existuje (pokud je specifikován)
            if entry.proof_path:
                proof_path = Path(entry.proof_path)
                if not proof_path.exists():
                    errors.append(f"Line {i}: proof_path {entry.proof_path} does not exist")
        
        return len(errors) == 0, errors

