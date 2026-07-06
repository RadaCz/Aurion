"""
Append-Only File Operations

Atomic append s ochranou proti přerušení.
"""
import os
import tempfile
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


def atomic_append(file_path: Path, content: bytes) -> None:
    """
    Atomicky přidat obsah na konec souboru.
    
    Postup:
    1. Vytvořit temp soubor
    2. Zkopírovat existující obsah (pokud existuje)
    3. Přidat nový obsah
    4. Atomicky přejmenovat (replace)
    
    Args:
        file_path: Cesta k souboru
        content: Obsah k přidání (bytes)
    """
    file_path = Path(file_path).resolve()
    
    # Vytvořit temp soubor ve stejném adresáři
    temp_file = file_path.with_suffix('.tmp')
    
    try:
        # Zkopírovat existující obsah (pokud existuje)
        if file_path.exists():
            with open(file_path, 'rb') as f:
                existing_content = f.read()
        else:
            existing_content = b''
        
        # Zapsat do temp souboru
        with open(temp_file, 'wb') as f:
            f.write(existing_content)
            f.write(content)
        
        # Atomicky přejmenovat
        temp_file.replace(file_path)
        
    except Exception as e:
        logger.error(f"Failed to atomic append to {file_path}: {e}")
        if temp_file.exists():
            temp_file.unlink()
        raise


def recover_partial_writes(ledger_file: Path) -> None:
    """
    Obnovit z částečných zápisů.
    
    Pokud existuje .tmp soubor, zkusit ho použít nebo odstranit.
    
    Args:
        ledger_file: Cesta k ledger souboru
    """
    ledger_file = Path(ledger_file).resolve()
    temp_file = ledger_file.with_suffix('.tmp')
    
    if temp_file.exists():
        # Zkontrolovat, zda je temp soubor validní
        try:
            # Zkusit načíst jako JSONL (zkontrolovat, zda každý řádek je validní JSON)
            with open(temp_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        import json
                        json.loads(line)  # Validace JSON
            
            # Temp soubor je validní, použít ho
            logger.info(f"Recovering partial write from {temp_file}")
            temp_file.replace(ledger_file)
        except Exception as e:
            # Temp soubor je poškozený, odstranit
            logger.warning(f"Partial write {temp_file} is corrupted, removing: {e}")
            temp_file.unlink()

