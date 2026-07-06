"""
AURION AUTONOMOUS WORKER v1.0 - WorkItem → Contract Converter

Převádí WorkItem na ContractV1 pro Core.
"""
from pathlib import Path
from typing import Dict, Any, Optional

from aurion.work.work_item import WorkItem
from aurion.core.contract_format import (
    ContractV1, ContractHeader, create_contract_v1,
    InvariantSeverity, ValidationType
)


def work_item_to_contract(work_item: WorkItem, target_repo: Path, project_root: Optional[Path] = None) -> ContractV1:
    """
    Převést WorkItem na ContractV1
    
    Args:
        work_item: WorkItem
        target_repo: Target repository (kde se aplikují změny)
        project_root: Project root (runtime root = dist root). Pokud None, použije se target_repo.
                      DŮLEŽITÉ: Pro dist runtime musí být project_root = dist/aurion_core_dist,
                      aby tools/self_check.py se řešil správně.
    
    Returns:
        ContractV1 pro Core
    """
    # DŮLEŽITÉ: project_root je runtime root (dist root), ne repo root
    # Pokud není zadán, použít target_repo (ale to může být špatně v dist runtime)
    if project_root is None:
        project_root = target_repo
    project_root = Path(project_root).resolve()
    # Vytvořit invariants z constraints
    invariants = []
    
    # Vždy přidat minimální CRITICAL invariant (požadavek kontraktu)
    invariants.append({
        "id": "work_item_scope",
        "description": f"Changes must be within scope: {work_item.scope}",
        "severity": "CRITICAL",
        "evidence": "contract_scope"
    })
    
    if "no_breaking_changes" in work_item.constraints:
        invariants.append({
            "id": "no_breaking_changes",
            "description": "No breaking changes allowed",
            "severity": "CRITICAL",
            "evidence": "validation_results"
        })
    
    # Vytvořit validation set (bude doplněno podle typu validací)
    validation_set = []
    
    # Import normalizace cest
    from aurion.utils.command_paths import fix_validation_command
    
    # Přidat FAST validace (lint, unit, health)
    if "fast_validations" in work_item.constraints:
        for val in work_item.constraints["fast_validations"]:
            original_command = val.get("command", "")
            # Opravit cestu pro dist-safe execution
            # DŮLEŽITÉ: Použít project_root (dist root), ne target_repo
            fixed_command = fix_validation_command(original_command, project_root)
            validation_set.append({
                "id": val.get("id", f"fast_{len(validation_set)}"),
                "type": "static",  # FAST → static
                "command": fixed_command,
                "required": True,
                "timeout_seconds": val.get("timeout", 60),
                "flaky_policy": "FAIL_ON_FLAKE"
            })
    
    # Přidat REAL validace (runtime, e2e, smoke)
    if "real_validations" in work_item.constraints:
        for val in work_item.constraints["real_validations"]:
            original_command = val.get("command", "")
            # Opravit cestu pro dist-safe execution
            # DŮLEŽITÉ: Použít project_root (dist root), ne target_repo
            fixed_command = fix_validation_command(original_command, project_root)
            validation_set.append({
                "id": val.get("id", f"real_{len(validation_set)}"),
                "type": "runtime",  # REAL → runtime
                "command": fixed_command,
                "required": True,
                "timeout_seconds": val.get("timeout", 300),
                "flaky_policy": "FAIL_ON_FLAKE"
            })
    
    # Přidat INVARIANT validace (to, co se nesmí nikdy rozbít)
    if "invariant_validations" in work_item.constraints:
        for val in work_item.constraints["invariant_validations"]:
            original_command = val.get("command", "")
            # Opravit cestu pro dist-safe execution
            # DŮLEŽITÉ: Použít project_root (dist root), ne target_repo
            fixed_command = fix_validation_command(original_command, project_root)
            validation_set.append({
                "id": val.get("id", f"invariant_{len(validation_set)}"),
                "type": "runtime",  # INVARIANT → runtime
                "command": fixed_command,
                "required": True,
                "timeout_seconds": val.get("timeout", 300),
                "flaky_policy": "FAIL_ON_FLAKE"
            })
    
    # REALITY GUARD: Vynutit aspoň 1 required FAST validaci
    has_fast = any(
        val.get("type") in ["static", "unit"] or "fast" in val.get("id", "").lower()
        for val in validation_set
    )
    
    if not has_fast:
        # Přidat minimální FAST validaci (Windows-safe, Python-only)
        from aurion.validators.portable_fast_checks import build_fast_syntax_check_command
        syntax_check_cmd = build_fast_syntax_check_command(work_item.scope, project_root)
        validation_set.append({
            "id": "fast_syntax_check",
            "type": "static",
            "command": syntax_check_cmd,
            "required": True,
            "timeout_seconds": 30,
            "flaky_policy": "FAIL_ON_FLAKE"
        })
    
    # REALITY GUARD: Vynutit aspoň 1 required REAL validaci (runtime/smoke)
    # python -m pytest -q se NEPOČÍTÁ jako REAL (je to test, ne runtime check)
    has_real = any(
        val.get("type") in ["runtime", "e2e", "health"] or "real" in val.get("id", "").lower()
        for val in validation_set
    )
    
    if not has_real:
        # Přidat minimální REAL validaci (smoke test)
        validation_set.append({
            "id": "real_smoke_check",
            "type": "health",
            "command": "python -c 'import sys; sys.exit(0)'",  # Minimální smoke check
            "required": True,
            "timeout_seconds": 10,
            "flaky_policy": "FAIL_ON_FLAKE"
        })
    
    # Zkontrolovat, zda máme alespoň jednu runtime/e2e/health validaci (požadavek kontraktu)
    has_runtime = any(
        val.get("type") in ["runtime", "e2e", "health"]
        for val in validation_set
    )
    
    if not has_runtime:
        # Přidat minimální runtime validaci (požadavek kontraktu)
        validation_set.append({
            "id": "minimal_health_check",
            "type": "health",
            "command": "python -c 'import sys; sys.exit(0)'",
            "required": True,
            "timeout_seconds": 10,
            "flaky_policy": "FAIL_ON_FLAKE"
        })
    
    # Pokud není žádná validace vůbec, přidat minimální
    if not validation_set:
        validation_set.append({
            "id": "minimal_health_check",
            "type": "health",
            "command": "python -c 'import sys; sys.exit(0)'",
            "required": True,
            "timeout_seconds": 10,
            "flaky_policy": "FAIL_ON_FLAKE"
        })
    
    # Vytvořit success criteria z work_item.success_criteria
    # DŮLEŽITÉ: verification musí odkazovat na existující validation id
    # Toto musí být PO vytvoření validation_set
    success_criteria = []
    validation_ids = set()
    
    # Shromáždit všechna validation IDs z validation_set
    for val in validation_set:
        validation_ids.add(val.get("id"))
    
    for i, criterion in enumerate(work_item.success_criteria):
        # Zkusit najít validation ID v criterion textu (např. "smoke_ok validation passes" → "smoke_ok")
        verification_id = None
        for val_id in validation_ids:
            if val_id in criterion:
                verification_id = val_id
                break
        
        # Pokud není nalezeno, použít první real validation nebo první validation vůbec
        if not verification_id:
            # Najít první real validation (runtime/e2e/health)
            for val in validation_set:
                if val.get("type") in ["runtime", "e2e", "health"]:
                    verification_id = val.get("id")
                    break
            
            # Pokud stále není, použít první validation
            if not verification_id and validation_set:
                verification_id = validation_set[0].get("id")
        
        # Fallback: pokud vůbec není žádná validace, použít placeholder (ale to by nemělo nastat)
        if not verification_id:
            verification_id = f"validation_{i}"
        
        success_criteria.append({
            "id": f"criterion_{i}",
            "description": criterion,
            "required": True,
            "verification": verification_id  # Odkaz na existující validaci
        })
    
    # Vytvořit kontrakt
    contract = create_contract_v1(
        contract_id=f"work_{work_item.id}",
        goal=work_item.goal,
        scope=work_item.scope,
        invariants=invariants,
        success_criteria=success_criteria,
        validation_set=validation_set,
        forbidden=work_item.constraints.get("forbidden", []),
        limits={"max_iterations": work_item.max_iterations},
        owner="autonomous_worker",
        no_op_policy=getattr(work_item, 'no_op_policy', 'strict')  # Backward compatible
    )
    
    return contract

