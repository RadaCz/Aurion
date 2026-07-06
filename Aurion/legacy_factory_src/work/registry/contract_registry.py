"""
Contract Registry — Katalog kontraktů

Ukládá kontrakty do work/contracts/<contract_id>.json
Udržuje index work/contracts/index.json
"""
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

from aurion.core.contract_format import ContractV1
from aurion.work.registry.ids import compute_contract_id

logger = logging.getLogger(__name__)


class ContractRegistry:
    """
    Registry pro ukládání a indexování kontraktů.
    
    Vlastnosti:
    - Dedup: stejný contract_id → jeden soubor
    - Index: automaticky aktualizovaný
    - Determinismus: contract_id je odvozený z obsahu
    """
    
    def __init__(self, work_root: Path):
        """
        Args:
            work_root: Root adresář pro work/ (např. project_root / "work")
        """
        self.work_root = Path(work_root).resolve()
        self.contracts_dir = self.work_root / "contracts"
        self.index_file = self.contracts_dir / "index.json"
        
        # Vytvořit adresáře
        self.contracts_dir.mkdir(parents=True, exist_ok=True)
        
        # Načíst nebo vytvořit index
        self._load_index()
    
    def _load_index(self) -> None:
        """Načíst index ze souboru"""
        if self.index_file.exists():
            try:
                with open(self.index_file, 'r', encoding='utf-8') as f:
                    self.index = json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                logger.warning(f"Failed to load index: {e}. Creating new index.")
                self.index = {"contracts": [], "schema_version": "1.0"}
        else:
            self.index = {"contracts": [], "schema_version": "1.0"}
    
    def _save_index(self) -> None:
        """Uložit index do souboru"""
        # Řadit podle created_at (nejnovější první)
        contracts = sorted(
            self.index["contracts"],
            key=lambda x: x.get("created_at", ""),
            reverse=True
        )
        self.index["contracts"] = contracts
        
        # Atomicky uložit (temp + rename)
        temp_file = self.index_file.with_suffix('.tmp')
        try:
            with open(temp_file, 'w', encoding='utf-8') as f:
                json.dump(self.index, f, indent=2, ensure_ascii=False)
            temp_file.replace(self.index_file)
        except Exception as e:
            logger.error(f"Failed to save index: {e}")
            if temp_file.exists():
                temp_file.unlink()
            raise
    
    def register(self, contract: ContractV1, source: str = "manual") -> str:
        """
        Zaregistrovat kontrakt do registry.
        
        Args:
            contract: ContractV1 objekt
            source: Zdroj kontraktu ("autopilot", "manual", "factory")
            
        Returns:
            contract_id
        """
        # Vypočítat contract_id
        contract_id = compute_contract_id(contract)
        
        # Zkontrolovat, zda už existuje
        contract_file = self.contracts_dir / f"{contract_id}.json"
        
        if contract_file.exists():
            # Dedup: kontrakt už existuje, neukládat znovu
            logger.debug(f"Contract {contract_id} already exists, skipping write")
        else:
            # Uložit kontrakt
            contract_dict = contract.to_dict()
            with open(contract_file, 'w', encoding='utf-8') as f:
                json.dump(contract_dict, f, indent=2, ensure_ascii=False)
            logger.info(f"Registered contract {contract_id}")
        
        # Aktualizovat index (i když soubor už existuje, může být nový záznam)
        self._update_index(contract_id, contract, source)
        
        return contract_id
    
    def _update_index(self, contract_id: str, contract: ContractV1, source: str) -> None:
        """Aktualizovat index s novým kontraktem"""
        # Zkontrolovat, zda už je v indexu
        existing = next(
            (c for c in self.index["contracts"] if c["contract_id"] == contract_id),
            None
        )
        
        if existing:
            # Už je v indexu, neaktualizovat
            return
        
        # Přidat do indexu
        entry = {
            "contract_id": contract_id,
            "created_at": contract.header.created_at,
            "goal": contract.header.goal[:100] if contract.header.goal else "",  # Stručný text
            "validations_count": len(contract.validation_set),
            "invariants_count": len(contract.invariants),
            "source": source,
            "schema_version": "1.0"
        }
        
        self.index["contracts"].append(entry)
        self._save_index()
    
    def get(self, contract_id: str) -> Optional[ContractV1]:
        """
        Načíst kontrakt z registry.
        
        Args:
            contract_id: ID kontraktu
            
        Returns:
            ContractV1 nebo None pokud neexistuje
        """
        contract_file = self.contracts_dir / f"{contract_id}.json"
        
        if not contract_file.exists():
            return None
        
        try:
            with open(contract_file, 'r', encoding='utf-8') as f:
                contract_dict = json.load(f)
            return ContractV1.from_dict(contract_dict)
        except (json.JSONDecodeError, IOError, KeyError) as e:
            logger.error(f"Failed to load contract {contract_id}: {e}")
            return None
    
    def list_contracts(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Seznam kontraktů z indexu.
        
        Args:
            limit: Maximální počet (None = všechny)
            
        Returns:
            List záznamů z indexu
        """
        contracts = self.index["contracts"]
        if limit:
            contracts = contracts[:limit]
        return contracts

