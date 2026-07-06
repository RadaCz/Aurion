"""
AURION CORE — REFERENCE IMPLEMENTATION 1.0

⚠️ Tohle není produkční kód.
Tohle je kanonický tvar logiky, podle kterého se všechno ostatní musí ohýbat.

Aurion Core není chytrý.
Aurion Core je neúprosný.
"""
import json
import logging
from dataclasses import dataclass, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Dict, Any, List, Optional, Protocol, Callable

from aurion.core.aurion_core import (
    Contract,
    ValidationResult,
    Verdict,
    CoreState,
    CoreStateMachine
)
# Importy jsou relativní - dist je self-contained

logger = logging.getLogger(__name__)


# ============================================================================
# PROTOCOLS (rozhraní pro externí komponenty)
# ============================================================================

class Planner(Protocol):
    """Planner - navrhuje kroky (může být mockován)"""
    def propose_step(self, contract: Contract, repo_state: Dict[str, Any]) -> Dict[str, Any]:
        """Navrhnout krok"""
        ...


class Executor(Protocol):
    """Executor - provádí změny (může být mockován)"""
    def apply(self, plan: Dict[str, Any], repo_state: Dict[str, Any]) -> Dict[str, Any]:
        """Aplikovat změny"""
        ...


class Validator(Protocol):
    """
    Validator - sbírá důkazy (NESMÍ být mockován)
    
    Validator:
    - nesmí maskovat chyby
    - nesmí upravovat stav
    - nesmí rozhodovat
    
    Validator:
    - sbírá důkazy
    - vrací strukturovaný výsledek
    - neinterpretuje
    """
    def run_all(self, contract: Contract, repo_state: Dict[str, Any]) -> List[ValidationResult]:
        """Spustit všechny validace"""
        ...


class DecisionEngine(Protocol):
    """
    Decision Engine - rozhoduje (NESMÍ být mockován)
    
    Kanonická rozhodovací tabulka:
    - Jakýkoliv FAIL → ROLLBACK
    - Chybějící validace → ROLLBACK
    - Nejednoznačný výsledek → ROLLBACK
    - Vše PASS + kontrakt splněn → FREEZE
    - Vše PASS, kontrakt nesplněn → CONTINUE
    """
    def decide(
        self,
        validation_result: List[ValidationResult],
        contract: Contract
    ) -> Verdict:
        """Rozhodnout"""
        ...


class RollbackExecutor(Protocol):
    """Rollback Executor - vrací změny zpět"""
    def rollback(self, repo_state: Dict[str, Any]) -> bool:
        """Vrátit změny zpět"""
        ...


class FreezeExecutor(Protocol):
    """Freeze Executor - vytváří gold stav"""
    def freeze(self, repo_state: Dict[str, Any]) -> str:
        """Vytvořit freeze (vrátí freeze_id)"""
        ...


# ============================================================================
# TVRDÉ GUARDY (Posvátné)
# ============================================================================

def _guard_contract_required(contract: Contract):
    """
    Guard: Contract je povinný
    
    Invalid kontrakt = hard fail (bez běhu)
    """
    assert contract is not None, "[CORE_GUARD] Contract is required"
    assert contract.contract_id, "[CORE_GUARD] Contract must have contract_id"
    assert contract.invariants is not None, "[CORE_GUARD] Contract must have invariants"
    assert contract.success_criteria is not None, "[CORE_GUARD] Contract must have success_criteria"
    assert contract.validation_set is not None, "[CORE_GUARD] Contract must have validation_set"


def _guard_validation_required_before_decision(
    validation_result: List[ValidationResult],
    decision: Verdict
):
    """
    Guard: Validace je vždy před rozhodnutím
    
    Žádné rozhodnutí bez validace.
    """
    assert validation_result is not None, "[CORE_GUARD] Validation result required before decision"
    # Poznámka: Prázdný validation_result je OK (znamená chybějící validace → ROLLBACK)
    # Guard pouze kontroluje, že validace byla spuštěna (validation_result není None)
    # Decision engine pak rozhodne na základě výsledků (i když jsou prázdné)


def _guard_audit_required_before_decision(audit: 'AuditLog', decision: Verdict):
    """
    Guard: Audit zapisuje dřív než se rozhodne
    
    Rozhodnutí bez záznamu = neplatné rozhodnutí.
    """
    # Audit musí mít záznam validace před rozhodnutím
    # Zkontrolovat, zda poslední event před rozhodnutím je VALIDATION
    if len(audit.events) > 0:
        last_event = audit.events[-1]
        # Pokud je poslední event DECISION, pak před ním musí být VALIDATION
        if last_event.event_type == "DECISION":
            # Najít poslední VALIDATION před tímto DECISION
            validation_event = audit.get_last_event("VALIDATION")
            assert validation_event is not None, \
                "[CORE_GUARD] Validation must be audited before decision"
            # Zkontrolovat, že VALIDATION je před DECISION v pořadí
            validation_index = audit.events.index(validation_event)
            decision_index = audit.events.index(last_event)
            assert validation_index < decision_index, \
                "[CORE_GUARD] Validation must be audited before decision (order violation)"


def _guard_only_freeze_or_rollback_endings(verdict: Verdict):
    """
    Guard: Pouze FREEZE nebo ROLLBACK jsou legální konce
    
    CONTINUE není finální verdikt.
    """
    assert verdict in [Verdict.FREEZE, Verdict.ROLLBACK], \
        f"[CORE_GUARD] Only FREEZE or ROLLBACK are valid endings, got {verdict.value}"


# ============================================================================
# AUDIT LOG (NESMÍ být mockován)
# ============================================================================

@dataclass
class AuditEvent:
    """Audit event"""
    event_type: str
    timestamp: str
    data: Dict[str, Any]
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class AuditLog:
    """
    Audit Log - zapisuje historii (NESMÍ být mockován)
    
    Invariant: Audit zapisuje dřív než se rozhodne.
    Rozhodnutí bez záznamu = neplatné rozhodnutí.
    """
    
    def __init__(self, project_root: Path, run_id: str):
        self.project_root = project_root
        self.run_id = run_id
        self.events: List[AuditEvent] = []
        self.audit_dir = project_root / "logs" / "aurion_core" / "audit"
        self.audit_dir.mkdir(parents=True, exist_ok=True)
        self.audit_file = self.audit_dir / f"{run_id}.jsonl"
    
    def start_run(self, contract: Contract, repo_state: Dict[str, Any]):
        """Začátek běhu"""
        event = AuditEvent(
            event_type="RUN_START",
            timestamp=datetime.now().isoformat() + "Z",
            data={
                "contract_id": contract.contract_id,
                "repo_state_hash": self._hash_state(repo_state)
            }
        )
        self._write_event(event)
        self.events.append(event)
    
    def start_iteration(self, iteration: int):
        """Začátek iterace"""
        event = AuditEvent(
            event_type="ITERATION_START",
            timestamp=datetime.now().isoformat() + "Z",
            data={"iteration": iteration}
        )
        self._write_event(event)
        self.events.append(event)
    
    def record_plan(self, plan: Dict[str, Any]):
        """Zaznamenat plán"""
        event = AuditEvent(
            event_type="PLAN",
            timestamp=datetime.now().isoformat() + "Z",
            data={"plan": plan}
        )
        self._write_event(event)
        self.events.append(event)
    
    def record_changes(self, changes: Dict[str, Any]):
        """Zaznamenat změny"""
        event = AuditEvent(
            event_type="CHANGES",
            timestamp=datetime.now().isoformat() + "Z",
            data={"changes": changes}
        )
        self._write_event(event)
        self.events.append(event)
    
    def record_validation(self, validation_result: List[ValidationResult]):
        """Zaznamenat validaci (PŘED rozhodnutím)"""
        event = AuditEvent(
            event_type="VALIDATION",
            timestamp=datetime.now().isoformat() + "Z",
            data={
                "validation_results": [vr.to_dict() for vr in validation_result]
            }
        )
        self._write_event(event)
        self.events.append(event)
    
    def record_decision(self, decision: Verdict, reasoning: str):
        """Zaznamenat rozhodnutí (PO validaci)"""
        event = AuditEvent(
            event_type="DECISION",
            timestamp=datetime.now().isoformat() + "Z",
            data={
                "verdict": decision.value,
                "reasoning": reasoning
            }
        )
        self._write_event(event)
        self.events.append(event)
    
    def record_event(self, event_type: str, data: Dict[str, Any]):
        """Zaznamenat obecný event"""
        event = AuditEvent(
            event_type=event_type,
            timestamp=datetime.now().isoformat() + "Z",
            data=data
        )
        self._write_event(event)
        self.events.append(event)
    
    def close_run(self, final_verdict: Verdict):
        """Uzavřít běh"""
        event = AuditEvent(
            event_type="RUN_CLOSE",
            timestamp=datetime.now().isoformat() + "Z",
            data={
                "final_verdict": final_verdict.value,
                "total_events": len(self.events)
            }
        )
        self._write_event(event)
        self.events.append(event)
    
    def _write_event(self, event: AuditEvent):
        """Zapsat event do souboru (okamžitě)"""
        with open(self.audit_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(event.to_dict(), ensure_ascii=False) + '\n')
    
    def _hash_state(self, state: Dict[str, Any]) -> str:
        """Vypočítat hash stavu"""
        import hashlib
        return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()[:16]
    
    def get_last_event(self, event_type: str) -> Optional[AuditEvent]:
        """Získat poslední event daného typu"""
        for event in reversed(self.events):
            if event.event_type == event_type:
                return event
        return None


# ============================================================================
# KANONICKÝ BĚH CORE
# ============================================================================

@dataclass
class RunLimits:
    """Limity běhu"""
    max_iterations: int = 10
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'RunLimits':
        return cls(**data)


@dataclass
class RunResult:
    """Výsledek běhu"""
    verdict: Verdict
    iterations: int
    final_verdict: Verdict
    audit_log_path: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "verdict": self.verdict.value,
            "iterations": self.iterations,
            "final_verdict": self.final_verdict.value,
            "audit_log_path": self.audit_log_path
        }


def run_aurion_core(
    contract: Contract,
    repo_state: Dict[str, Any],
    limits: RunLimits,
    planner: Planner,
    executor: Executor,
    validator: Validator,
    decision_engine: DecisionEngine,
    rollback_executor: RollbackExecutor,
    freeze_executor: FreezeExecutor,
    project_root: Path,
    run_id: Optional[str] = None
) -> RunResult:
    """
    Kanonický běh Core (REFERENCE IMPLEMENTATION)
    
    ⚠️ Tohle není produkční kód.
    Tohle je kanonický tvar logiky, podle kterého se všechno ostatní musí ohýbat.
    
    Invarianty:
    1. Validace je vždy před rozhodnutím (VALIDATE → DECIDE)
    2. Iteration limit ≠ verdict (limit ukončí generování změn, NEukončí ověřování reality)
    3. Audit zapisuje dřív než se rozhodne
    
    Args:
        contract: Kontrakt
        repo_state: Stav repozitáře
        limits: Limity běhu
        planner: Planner (může být mockován)
        executor: Executor (může být mockován)
        validator: Validator (NESMÍ být mockován)
        decision_engine: Decision Engine (NESMÍ být mockován)
        rollback_executor: Rollback Executor
        freeze_executor: Freeze Executor
        project_root: Root projektu
        run_id: ID běhu (volitelné)
    
    Returns:
        RunResult s verdiktem
    """
    if run_id is None:
        run_id = f"run_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}"
    
    # GUARD: Contract je povinný
    _guard_contract_required(contract)
    
    # Vytvořit audit log
    audit = AuditLog(project_root, run_id)
    audit.start_run(contract, repo_state)
    
    # Validovat kontrakt (hard fail if invalid)
    if not _validate_contract(contract):
        audit.record_event("CONTRACT_INVALID", {"error": "Contract validation failed"})
        audit.close_run(Verdict.ROLLBACK)
        raise ValueError(f"[AURION_CORE] Invalid contract: {contract.contract_id}")
    
    iteration = 0
    
    # Hlavní iterační smyčka
    while iteration < limits.max_iterations:
        audit.start_iteration(iteration)
        
        # PLAN
        plan = planner.propose_step(contract, repo_state)
        audit.record_plan(plan)
        
        # APPLY
        changes = executor.apply(plan, repo_state)
        audit.record_changes(changes)
        
        # VALIDATE (vždy před rozhodnutím)
        validation_result = validator.run_all(contract, repo_state)
        audit.record_validation(validation_result)  # Audit PŘED rozhodnutím
        
        # DECIDE (vždy po validaci)
        decision = decision_engine.decide(validation_result, contract)
        
        # GUARD: Validace je vždy před rozhodnutím
        _guard_validation_required_before_decision(validation_result, decision)
        
        reasoning = _get_decision_reasoning(decision, validation_result, contract)
        audit.record_decision(decision, reasoning)  # Audit PO validaci, PŘED akcí
        
        # GUARD: Audit zapisuje dřív než se rozhodne
        _guard_audit_required_before_decision(audit, decision)
        
        # Akce podle rozhodnutí
        if decision == Verdict.ROLLBACK:
            # GUARD: Pouze FREEZE nebo ROLLBACK jsou legální konce
            _guard_only_freeze_or_rollback_endings(decision)
            rollback_executor.rollback(repo_state)
            audit.close_run(Verdict.ROLLBACK)
            return RunResult(
                verdict=Verdict.ROLLBACK,
                iterations=iteration + 1,
                final_verdict=Verdict.ROLLBACK,
                audit_log_path=str(audit.audit_file)
            )
        
        if decision == Verdict.FREEZE:
            # GUARD: Pouze FREEZE nebo ROLLBACK jsou legální konce
            _guard_only_freeze_or_rollback_endings(decision)
            freeze_id = freeze_executor.freeze(repo_state)
            audit.record_event("FREEZE_CREATED", {"freeze_id": freeze_id})
            audit.close_run(Verdict.FREEZE)
            return RunResult(
                verdict=Verdict.FREEZE,
                iterations=iteration + 1,
                final_verdict=Verdict.FREEZE,
                audit_log_path=str(audit.audit_file)
            )
        
        # CONTINUE - pokračovat v iteraci
        iteration += 1
    
    # Iteration limit reached → stále musí validovat & rozhodnout
    audit.record_event("ITERATION_LIMIT_REACHED", {"iterations": iteration})
    
    # INVARIANT: Limit ukončí generování změn, NEukončí ověřování reality
    # Stále musíme validovat a rozhodnout
    
    validation_result = validator.run_all(contract, repo_state)
    audit.record_validation(validation_result)  # Audit PŘED rozhodnutím
    
    decision = decision_engine.decide(validation_result, contract)
    
    # GUARD: Validace je vždy před rozhodnutím
    _guard_validation_required_before_decision(validation_result, decision)
    
    reasoning = _get_decision_reasoning(decision, validation_result, contract)
    audit.record_decision(decision, reasoning)  # Audit PO validaci
    
    # GUARD: Audit zapisuje dřív než se rozhodne
    _guard_audit_required_before_decision(audit, decision)
    
    # Finální akce podle rozhodnutí
    if decision == Verdict.FREEZE:
        # GUARD: Pouze FREEZE nebo ROLLBACK jsou legální konce
        _guard_only_freeze_or_rollback_endings(decision)
        freeze_id = freeze_executor.freeze(repo_state)
        audit.record_event("FREEZE_CREATED", {"freeze_id": freeze_id})
        audit.close_run(Verdict.FREEZE)
        return RunResult(
            verdict=Verdict.FREEZE,
            iterations=iteration,
            final_verdict=Verdict.FREEZE,
            audit_log_path=str(audit.audit_file)
        )
    
    # ROLLBACK (default pokud není FREEZE)
    # GUARD: Pouze FREEZE nebo ROLLBACK jsou legální konce
    _guard_only_freeze_or_rollback_endings(Verdict.ROLLBACK)
    rollback_executor.rollback(repo_state)
    audit.close_run(Verdict.ROLLBACK)
    return RunResult(
        verdict=Verdict.ROLLBACK,
        iterations=iteration,
        final_verdict=Verdict.ROLLBACK,
        audit_log_path=str(audit.audit_file)
    )


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def _validate_contract(contract: Contract) -> bool:
    """Validovat kontrakt (hard fail if invalid)"""
    if not contract.contract_id:
        return False
    
    if contract.invariants is None:
        return False
    
    if contract.success_criteria is None:
        return False
    
    if contract.validation_set is None:
        return False
    
    return True


def _get_decision_reasoning(
    decision: Verdict,
    validation_result: List[ValidationResult],
    contract: Contract
) -> str:
    """Získat reasoning pro rozhodnutí"""
    if decision == Verdict.ROLLBACK:
        failures = [vr for vr in validation_result if not vr.passed]
        if failures:
            return f"Validation failures: {len(failures)}"
        missing = len(contract.validation_set) - len(validation_result)
        if missing > 0:
            return f"Missing validations: {missing}"
        return "Ambiguous or incomplete validation results"
    elif decision == Verdict.FREEZE:
        return "All validations passed, contract fulfilled"
    else:
        return "All validations passed, contract not yet fulfilled"


# ============================================================================
# CANONICAL DECISION ENGINE
# ============================================================================

class CanonicalDecisionEngine:
    """
    Kanonická Decision Engine (tvrdá logika)
    
    Kanonická rozhodovací tabulka:
    - Jakýkoliv FAIL → ROLLBACK
    - Chybějící validace → ROLLBACK
    - Nejednoznačný výsledek → ROLLBACK
    - Vše PASS + kontrakt splněn → FREEZE
    - Vše PASS, kontrakt nesplněn → CONTINUE
    
    Podporuje Contract Format 1.0:
    - CRITICAL invariant FAIL = ROLLBACK vždy
    - Required validace musí být PASS
    - Flaky/unknown/timeout u required = FAIL → rollback
    """
    
    def decide(
        self,
        validation_result: List[ValidationResult],
        contract: Contract
    ) -> Verdict:
        """
        Rozhodnout podle kanonické tabulky
        
        Args:
            validation_result: Výsledky validací
            contract: Kontrakt (legacy Contract nebo ContractV1)
        
        Returns:
            Verdict (FREEZE / ROLLBACK / CONTINUE)
        """
        # Zkontrolovat, zda je to ContractV1
        from aurion.core.contract_format import ContractV1
        is_contract_v1 = isinstance(contract, ContractV1)
        
        if is_contract_v1:
            return self._decide_v1(validation_result, contract)
        else:
            return self._decide_legacy(validation_result, contract)
    
    def _decide_v1(
        self,
        validation_result: List[ValidationResult],
        contract: 'ContractV1'
    ) -> Verdict:
        """
        Rozhodnout podle Contract Format 1.0
        
        Verdikt FREEZE je povolen pouze když:
        - všechny required validace = PASS
        - žádný CRITICAL invariant = FAIL
        - všechna required success criteria = SPLNĚNA
        """
        # 1. CRITICAL invariant FAIL = ROLLBACK vždy
        critical_invariants = contract.get_critical_invariants()
        for inv in critical_invariants:
            # Najít validaci pro tento invariant
            inv_validation = None
            for vr in validation_result:
                if vr.validation_id == inv.evidence or vr.validation_type == "invariant":
                    inv_validation = vr
                    break
            
            if inv_validation and not inv_validation.passed:
                return Verdict.ROLLBACK
        
        # 2. Jakýkoliv required validace FAIL → ROLLBACK
        required_validations = contract.get_required_validations()
        required_ids = {val.id for val in required_validations}
        
        for vr in validation_result:
            if vr.validation_id in required_ids and not vr.passed:
                return Verdict.ROLLBACK
        
        # 3. Chybějící required validace → ROLLBACK
        provided_ids = {vr.validation_id for vr in validation_result}
        missing_required = [val.id for val in required_validations if val.id not in provided_ids]
        if missing_required:
            return Verdict.ROLLBACK
        
        # 4. Timeout/flaky u required validace → ROLLBACK
        for vr in validation_result:
            if vr.validation_id in required_ids:
                if vr.error and ("timeout" in vr.error.lower() or "flaky" in vr.error.lower()):
                    return Verdict.ROLLBACK
        
        # 5. Nejednoznačný výsledek → ROLLBACK
        ambiguous = any(
            vr.error and ("timeout" in vr.error.lower() or "ambiguous" in vr.error.lower() or "unknown" in vr.error.lower())
            for vr in validation_result
        )
        if ambiguous:
            return Verdict.ROLLBACK
        
        # 6. Všechny required validace PASS + žádný CRITICAL invariant FAIL
        # Zkontrolovat required success criteria
        required_success_criteria = contract.get_required_success_criteria()
        for sc in required_success_criteria:
            # Najít validaci pro toto kriterium
            sc_validation = None
            for vr in validation_result:
                if vr.validation_id == sc.verification:
                    sc_validation = vr
                    break
            
            if not sc_validation or not sc_validation.passed:
                # Required success criterion není splněno → CONTINUE (ne ROLLBACK, protože validace prošly)
                return Verdict.CONTINUE
        
        # 7. Vše PASS + všechny required success criteria splněny → FREEZE
        return Verdict.FREEZE
    
    def _decide_legacy(
        self,
        validation_result: List[ValidationResult],
        contract: Contract
    ) -> Verdict:
        """
        Rozhodnout podle legacy Contract formátu
        """
        # 1. Jakýkoliv FAIL → ROLLBACK
        failures = [vr for vr in validation_result if not vr.passed]
        if failures:
            return Verdict.ROLLBACK
        
        # 2. Chybějící validace → ROLLBACK
        required_count = len(contract.validation_set)
        actual_count = len(validation_result)
        if actual_count < required_count:
            return Verdict.ROLLBACK
        
        # 3. Nejednoznačný výsledek → ROLLBACK
        ambiguous = any(
            vr.error and ("timeout" in vr.error.lower() or "ambiguous" in vr.error.lower())
            for vr in validation_result
        )
        if ambiguous:
            return Verdict.ROLLBACK
        
        # 4. Vše PASS + kontrakt splněn → FREEZE
        contract_fulfilled = _check_contract_fulfilled(contract, validation_result)
        if contract_fulfilled:
            return Verdict.FREEZE
        
        # 5. Vše PASS, kontrakt nesplněn → CONTINUE
        return Verdict.CONTINUE


def _check_contract_fulfilled(
    contract: Contract,
    validation_result: List[ValidationResult]
) -> bool:
    """Zkontrolovat, zda je kontrakt splněn"""
    # Zkontrolovat success criteria
    for criterion in contract.success_criteria:
        criterion_type = criterion.get("type", "unknown")
        criterion_value = criterion.get("value", None)
        validation_id = criterion.get("validation_id")
        
        # Najít relevantní validation result
        relevant_validation = None
        for vr in validation_result:
            if vr.validation_id == validation_id or vr.validation_type == criterion_type:
                relevant_validation = vr
                break
        
        if not relevant_validation or not relevant_validation.passed:
            return False
        
        # Zkontrolovat specifické hodnoty
        if criterion_value is not None:
            evidence_value = relevant_validation.evidence.get("value")
            if evidence_value != criterion_value:
                return False
    
    return True

