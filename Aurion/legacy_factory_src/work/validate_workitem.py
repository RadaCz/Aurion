"""
AURION AUTONOMOUS WORKER v1.0 - WorkItem Validator

Validuje WorkItem podle "golden path" pravidel.
"""
import json
from pathlib import Path
from typing import Dict, Any, List

from aurion.work.work_item import WorkItem


def validate_workitem(work_item_path: Path) -> tuple[bool, List[str]]:
    """
    Validovat WorkItem podle golden path pravidel
    
    Pravidla:
    - Musí mít scope (paths)
    - Musí mít forbidden
    - Musí mít alespoň 1 FAST validaci
    - Musí mít alespoň 1 REAL validaci (runtime/e2e/smoke)
    - Success criteria musí být měřitelné (odkazují na validation IDs)
    
    Args:
        work_item_path: Cesta k WorkItem JSON souboru
    
    Returns:
        (is_valid, list_of_errors)
    """
    errors: List[str] = []
    
    try:
        # Načíst WorkItem
        work_item = WorkItem.load(work_item_path)
    except Exception as e:
        return False, [f"Failed to load WorkItem: {e}"]
    
    # 1. Scope musí existovat
    if not work_item.scope:
        errors.append("WorkItem must have 'scope' (list of paths)")
    elif not isinstance(work_item.scope, list):
        errors.append("WorkItem.scope must be a list")
    elif len(work_item.scope) == 0:
        errors.append("WorkItem.scope must contain at least one path")
    
    # 2. Forbidden musí existovat (může být prázdný, ale musí být definován)
    if "forbidden" not in work_item.constraints:
        errors.append("WorkItem.constraints must have 'forbidden' (can be empty list)")
    
    # 3. Musí mít alespoň 1 FAST validaci
    fast_validations = work_item.constraints.get("fast_validations", [])
    if not fast_validations:
        errors.append("WorkItem must have at least one 'fast_validations' (lint/unit/static)")
    
    # 4. Musí mít alespoň 1 REAL validaci (runtime/e2e/smoke)
    real_validations = work_item.constraints.get("real_validations", [])
    if not real_validations:
        errors.append("WorkItem must have at least one 'real_validations' (runtime/e2e/smoke)")
    
    # 5. Success criteria musí odkazovat na existující validation IDs
    if not work_item.success_criteria:
        errors.append("WorkItem must have at least one 'success_criteria'")
    else:
        # Shromáždit všechna validation IDs
        all_validation_ids = set()
        for val in fast_validations:
            val_id = val.get("id") if isinstance(val, dict) else getattr(val, "id", None)
            if val_id:
                all_validation_ids.add(val_id)
        for val in real_validations:
            val_id = val.get("id") if isinstance(val, dict) else getattr(val, "id", None)
            if val_id:
                all_validation_ids.add(val_id)
        for val in work_item.constraints.get("invariant_validations", []):
            val_id = val.get("id") if isinstance(val, dict) else getattr(val, "id", None)
            if val_id:
                all_validation_ids.add(val_id)
        
        # Zkontrolovat, zda success_criteria odkazují na existující validation IDs
        for criterion in work_item.success_criteria:
            # Zkusit najít validation ID v criterion textu
            found = False
            for val_id in all_validation_ids:
                if val_id in criterion:
                    found = True
                    break
            
            if not found:
                errors.append(
                    f"Success criterion '{criterion}' does not reference any validation ID. "
                    f"Available IDs: {sorted(all_validation_ids)}"
                )
    
    return len(errors) == 0, errors

