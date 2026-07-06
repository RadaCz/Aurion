"""
AURION WORK ROOT — Single Source of Truth

Všechno (backlog, contracts, ledger, proofs) používá stejný work root.
"""
import os
from pathlib import Path
from typing import Optional


def get_work_root(project_root: Path) -> Path:
    """
    Získat work root adresář.
    
    Pravidla:
    1. Pokud je nastavena env var AURION_WORK_ROOT → použít ji
       (absolutní nebo relativní k project_root)
    2. Jinak → project_root / "work"
    
    Args:
        project_root: Root projektu
        
    Returns:
        Path to work root
    """
    project_root = Path(project_root).resolve()
    
    # Zkontrolovat env var
    env_work_root = os.environ.get("AURION_WORK_ROOT")
    if env_work_root:
        env_path = Path(env_work_root)
        # Pokud je absolutní, použít přímo
        if env_path.is_absolute():
            return env_path.resolve()
        # Jinak relativní k project_root
        return (project_root / env_path).resolve()
    
    # Default: project_root / "work"
    return (project_root / "work").resolve()

