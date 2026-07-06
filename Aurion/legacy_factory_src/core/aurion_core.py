"""
AURION CORE 1.0 - Autonomous Unified Runtime Intelligence & Orchestration Network

Účel: Autonomně rozhodovat, zda změna smí nebo nesmí změnit realitu repozitáře.

AURION CORE = Soudce + Brzda

Core:
- NEPLÁNUJE
- NEPÍŠE KÓD
- NEDĚLÁ KREATIVU

Core:
- vyhodnocuje kontrakty
- spouští validace
- rozhoduje
- vynucuje rollback / freeze
"""
import json
import logging
import hashlib
from dataclasses import dataclass, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from aurion.core.enforcement import (
    FreezeProvider,
    RollbackProvider,
    DefaultFreezeProvider,
    DefaultRollbackProvider
)

from aurion.core.audit_format import (
    AuditLogV1,
    AuditComponent,
    AuditEventType
)

logger = logging.getLogger(__name__)


class Verdict(Enum):
    """Verdikt AURION CORE - jediné možné konce běhu"""
    CONTINUE = "CONTINUE"  # Pokračovat v iteraci
    FREEZE = "FREEZE"  # Změna je schválena, vytvořit gold stav
    ROLLBACK = "ROLLBACK"  # Změna je zamítnuta, vrátit zpět


class CoreState(Enum):
    """
    AURION CORE STATE MACHINE 1.0 - Kanonický stavový automat
    
    Aurion NESMÍ mít jiné stavy.
    """
    INIT = "INIT"  # Načten kontrakt, načten repo state, připraven běh
    RUNNING = "RUNNING"  # Probíhají iterace: PLAN → APPLY → VALIDATE → DECIDE
    ROLLBACK = "ROLLBACK"  # Legální konec: změny zrušeny, návrat na poslední FREEZE
    FREEZE = "FREEZE"  # Legální konec: vytvořen nový gold state
    TERMINATED = "TERMINATED"  # Běh ukončen (po ROLLBACK nebo FREEZE)
    
    # ❌ NELEGÁLNÍ STAVY (NESMÍ EXISTOVAT)
    # PARTIAL_SUCCESS, SKIPPED_VALIDATION, EARLY_SUCCESS, UNKNOWN, MANUAL_OVERRIDE
    # Jakmile se objeví → BUG CORE


@dataclass
class Contract:
    """
    Kontrakt - POSVÁTNÝ
    
    Každý běh musí mít kontrakt.
    Kontrakt obsahuje:
    - Invariants: co se nesmí rozbít
    - Success Criteria: co musí platit
    - Validation Set: testy / checky / runtime důkazy
    """
    contract_id: str
    invariants: List[Dict[str, Any]]  # Co se nesmí rozbít
    success_criteria: List[Dict[str, Any]]  # Co musí platit
    validation_set: List[Dict[str, Any]]  # Testy / checky / runtime důkazy
    created_at: str  # ISO timestamp
    no_op_policy: str = "strict"  # "strict" or "allow_if_validations_pass" - backward compatible
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Contract':
        """Create from dictionary"""
        # Backward compatible: default to "strict" if not present
        no_op_policy = data.get("no_op_policy", "strict")
        data_with_policy = {**data, "no_op_policy": no_op_policy}
        return cls(**data_with_policy)


@dataclass
class ValidationResult:
    """Výsledek validace"""
    validation_id: str
    validation_type: str  # "test", "invariant", "success_criteria", "runtime"
    passed: bool
    evidence: Dict[str, Any]
    error: Optional[str] = None
    timestamp: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return asdict(self)


@dataclass
class CoreDecision:
    """
    Rozhodnutí AURION CORE
    
    Vstupy:
    - stav repa
    - kontrakt
    - výsledky validací
    - runtime signály
    
    Výstupy:
    - CONTINUE / ROLLBACK / FREEZE
    """
    decision_id: str
    verdict: Verdict
    contract_id: str
    validation_results: List[ValidationResult]
    reasoning: str  # Důvod rozhodnutí
    timestamp: str  # ISO timestamp
    repository_state_hash: Optional[str] = None  # Hash stavu repa pro reprodukovatelnost
    input_hash: Optional[str] = None  # Hash vstupů pro reprodukovatelnost
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        result = asdict(self)
        result['verdict'] = self.verdict.value
        return result


@dataclass
class CoreStateTransition:
    """Přechod stavu v state machine"""
    from_state: CoreState
    to_state: CoreState
    timestamp: str
    reason: str
    decision_id: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "from_state": self.from_state.value,
            "to_state": self.to_state.value,
            "timestamp": self.timestamp,
            "reason": self.reason,
            "decision_id": self.decision_id
        }


@dataclass
class RunHistory:
    """
    Historie běhu - kompletní záznam
    
    AXIOM 4: Historie je kompletní
    - Každý krok
    - Každé rozhodnutí
    - Každý důvod
    """
    run_id: str
    contract: Contract
    decisions: List[CoreDecision]
    iterations: int
    final_verdict: Verdict
    started_at: str
    ended_at: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        result = asdict(self)
        result['final_verdict'] = self.final_verdict.value
        return result


class CoreStateMachine:
    """
    AURION CORE STATE MACHINE 1.0
    
    Kanonický stavový automat s tvrdými pravidly přechodů.
    
    Přechody (tvrdá pravidla):
    - INIT → RUNNING: kontrakt validní
    - RUNNING → RUNNING: iterace pokračuje
    - RUNNING → ROLLBACK: fail / nejistota / chyba
    - RUNNING → FREEZE: všechny povinné validace OK
    - ROLLBACK → TERMINATED: rollback hotov
    - FREEZE → TERMINATED: freeze hotov
    
    ❌ Neexistuje přímý přechod INIT → FREEZE
    ❌ Neexistuje RUNNING → TERMINATED bez verdictu
    """
    
    # Povolené přechody
    ALLOWED_TRANSITIONS = {
        CoreState.INIT: {CoreState.RUNNING},
        CoreState.RUNNING: {CoreState.RUNNING, CoreState.ROLLBACK, CoreState.FREEZE},
        CoreState.ROLLBACK: {CoreState.TERMINATED},
        CoreState.FREEZE: {CoreState.TERMINATED},
        CoreState.TERMINATED: set()  # Terminální stav, žádné přechody
    }
    
    def __init__(self, run_id: str):
        """
        Initialize state machine
        
        Args:
            run_id: ID běhu
        """
        self.run_id = run_id
        self.current_state = CoreState.INIT
        self.transitions: List[CoreStateTransition] = []
        self._state_history: List[CoreState] = [CoreState.INIT]
    
    def transition(
        self,
        to_state: CoreState,
        reason: str,
        decision_id: Optional[str] = None
    ) -> bool:
        """
        Provede přechod stavu s validací
        
        Args:
            to_state: Cílový stav
            reason: Důvod přechodu
            decision_id: ID rozhodnutí (pokud je k dispozici)
        
        Returns:
            True pokud přechod je povolen, False pokud ne
        
        Raises:
            ValueError: Pokud přechod není povolen (BUG CORE)
        """
        from_state = self.current_state
        
        # Validace: je přechod povolen?
        allowed = CoreStateMachine.ALLOWED_TRANSITIONS.get(from_state, set())
        if to_state not in allowed:
            error_msg = (
                f"[BUG_CORE] Illegal state transition: {from_state.value} → {to_state.value}. "
                f"Allowed transitions from {from_state.value}: {[s.value for s in allowed]}"
            )
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        # Zakázané přechody (FORBIDDEN LIST)
        if from_state == CoreState.INIT and to_state == CoreState.FREEZE:
            error_msg = "[BUG_CORE] Forbidden transition: INIT → FREEZE (must go through RUNNING)"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        if from_state == CoreState.RUNNING and to_state == CoreState.TERMINATED:
            error_msg = "[BUG_CORE] Forbidden transition: RUNNING → TERMINATED (must have verdict: ROLLBACK or FREEZE)"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        # Provedení přechodu
        transition = CoreStateTransition(
            from_state=from_state,
            to_state=to_state,
            timestamp=datetime.now().isoformat() + "Z",
            reason=reason,
            decision_id=decision_id
        )
        
        self.transitions.append(transition)
        self.current_state = to_state
        self._state_history.append(to_state)
        
        logger.info(f"[AURION_CORE_STATE] {from_state.value} → {to_state.value}: {reason}")
        
        return True
    
    def get_state(self) -> CoreState:
        """Získat aktuální stav"""
        return self.current_state
    
    def get_transitions(self) -> List[CoreStateTransition]:
        """Získat historii přechodů"""
        return self.transitions.copy()
    
    def is_terminal(self) -> bool:
        """Zkontrolovat, zda je stav terminální"""
        return self.current_state == CoreState.TERMINATED
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "run_id": self.run_id,
            "current_state": self.current_state.value,
            "transitions": [t.to_dict() for t in self.transitions],
            "state_history": [s.value for s in self._state_history]
        }


class AurionCore:
    """
    AURION CORE - Autonomní runtime soudce
    
    Oficiální definice:
    AURION CORE je autonomní runtime soudce, který dovolí změnit realitu repozitáře
    pouze tehdy, když změna projde kontrakty, testy a validací; jinak se systém
    deterministicky vrátí zpět.
    
    Role:
    - ⚖️ AURION CORE (autorita) - má poslední slovo
    - NEPLÁNUJE (to dělá Planner)
    - NEPÍŠE KÓD (to dělá Executor)
    - NEDĚLÁ KREATIVU
    
    MINIMAL CORE:
    - Contract Loader
    - Validator Runner
    - Decision Engine
    - Rollback Executor
    - Freeze Executor
    - Audit Log
    """
    
    def __init__(
        self,
        project_root: Path,
        freeze_provider: Optional[FreezeProvider] = None,
        rollback_provider: Optional[RollbackProvider] = None
    ):
        """
        Initialize AURION CORE
        
        Args:
            project_root: Root path of the repository
            freeze_provider: Provider pro FREEZE enforcement (default: DefaultFreezeProvider)
            rollback_provider: Provider pro ROLLBACK enforcement (default: DefaultRollbackProvider)
        """
        self.project_root = Path(project_root).resolve()
        # DEPRECATED: history_dir - AuditLogV1 je jediný zdroj pravdy
        # self.history_dir je zachován jen pro kompatibilitu, ale NEPOUŽÍVÁ se
        self.state_machines: Dict[str, CoreStateMachine] = {}  # run_id -> state machine
        self.audit_logs: Dict[str, AuditLogV1] = {}  # run_id -> audit log
        
        # Dependency injection pro enforcement providers
        self.freeze_provider: FreezeProvider = freeze_provider or DefaultFreezeProvider()
        self.rollback_provider: RollbackProvider = rollback_provider or DefaultRollbackProvider()
        
        logger.info("[AURION_CORE] Initialized - Autonomous runtime judge with state machine (AuditLogV1 = source of truth)")
    
    def evaluate_contract(
        self,
        contract: Contract,
        repository_state: Dict[str, Any],
        validation_results: List[ValidationResult],
        runtime_signals: Optional[Dict[str, Any]] = None
    ) -> CoreDecision:
        """
        Vyhodnotit kontrakt a rozhodnout
        
        AXIOM 1: Realita > Plán
        - Testy, validace a runtime chování mají vyšší autoritu než plán
        
        AXIOM 2: Žádná změna bez verdiktu
        - Každý běh musí skončit jedním z: FREEZE, ROLLBACK
        - Neexistuje: "tak nějak", "skoro", "asi OK"
        
        AXIOM 3: Verdikt je reprodukovatelný
        - Stejný vstup + stejný stav → stejný výsledek
        
        Args:
            contract: Kontrakt s invariants, success_criteria, validation_set
            repository_state: Aktuální stav repozitáře
            validation_results: Výsledky validací
            runtime_signals: Runtime signály (volitelné)
        
        Returns:
            CoreDecision s verdiktem (CONTINUE / ROLLBACK / FREEZE)
        """
        decision_id = f"decision_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}"
        
        # AXIOM 3: Vypočítat hash vstupů pro reprodukovatelnost
        input_data = {
            "contract": contract.to_dict(),
            "repository_state": repository_state,
            "validation_results": [vr.to_dict() for vr in validation_results],
            "runtime_signals": runtime_signals or {}
        }
        input_hash = self._compute_hash(json.dumps(input_data, sort_keys=True))
        
        # AXIOM 3: Vypočítat hash stavu repa
        repo_state_hash = self._compute_hash(json.dumps(repository_state, sort_keys=True))
        
        # Rozhodovací logika (CORE LOGIC)
        verdict, reasoning = self._decide_verdict(
            contract=contract,
            validation_results=validation_results,
            runtime_signals=runtime_signals or {}
        )
        
        # AXIOM 2: evaluate_contract() je "soudce" → musí vracet jen FREEZE nebo ROLLBACK
        # CONTINUE smí existovat jen pro run_iteration() / iterativní běh, ne pro "finální posudek"
        if verdict == Verdict.CONTINUE:
            verdict = Verdict.ROLLBACK
            reasoning = f"Success criteria not met in final evaluation. {reasoning}"
            logger.warning(f"[AURION_CORE] AXIOM 2: evaluate_contract() returned CONTINUE, mapped to ROLLBACK")
        
        decision = CoreDecision(
            decision_id=decision_id,
            verdict=verdict,
            contract_id=contract.contract_id,
            validation_results=validation_results,
            reasoning=reasoning,
            timestamp=datetime.now().isoformat() + "Z",
            repository_state_hash=repo_state_hash,
            input_hash=input_hash
        )
        
        logger.info(f"[AURION_CORE] Decision {decision_id}: {verdict.value} - {reasoning}")
        
        return decision
    
    def _decide_verdict(
        self,
        contract: Contract,
        validation_results: List[ValidationResult],
        runtime_signals: Dict[str, Any]
    ) -> Tuple[Verdict, str]:
        """
        Rozhodovací logika (CORE LOGIC)
        
        Pravidla:
        - FAIL v jakékoliv kritické validaci → ROLLBACK
        - Nejednoznačnost → ROLLBACK
        - Chybějící data → ROLLBACK
        - PASS všech povinných checků → možnost FREEZE
        
        Rollback není chyba. Rollback = správný výsledek.
        """
        # Pravidlo 1: FAIL v jakékoliv kritické validaci → ROLLBACK
        critical_failures = [
            vr for vr in validation_results
            if not vr.passed and vr.validation_type in ["invariant", "test"]
        ]
        
        if critical_failures:
            reasons = [f"{vr.validation_type}: {vr.error or 'Failed'}" for vr in critical_failures]
            return Verdict.ROLLBACK, f"Critical validation failed: {'; '.join(reasons)}"
        
        # Pravidlo 2: Nejednoznačnost → ROLLBACK (s výjimkou no_op_policy)
        # Pokud máme smíšené výsledky (některé PASS, některé FAIL), ale nejsou kritické
        non_critical_failures = [
            vr for vr in validation_results
            if not vr.passed and vr.validation_type not in ["invariant", "test"]
        ]
        
        # Check for no_op_policy: if allow_if_validations_pass, tolerate no_op_guard failures
        no_op_policy = getattr(contract, 'no_op_policy', 'strict')
        if no_op_policy == "allow_if_validations_pass":
            # Filter out no_op_guard failures from non_critical_failures
            no_op_guard_failures = [vr for vr in non_critical_failures if vr.validation_id == "no_op_guard"]
            other_non_critical_failures = [vr for vr in non_critical_failures if vr.validation_id != "no_op_guard"]
            
            # If only no_op_guard failed and all other validations passed, allow it
            if len(no_op_guard_failures) > 0 and len(other_non_critical_failures) == 0:
                # Check that all other validations passed
                other_validations = [vr for vr in validation_results if vr.validation_id != "no_op_guard"]
                if all(vr.passed for vr in other_validations):
                    # All validations except no_op_guard passed, and no_op_policy allows it
                    logger.info(f"[AURION_CORE] no_op_policy=allow_if_validations_pass: tolerating no_op_guard failure")
                    # Continue to success criteria check (don't treat as ambiguous)
                    non_critical_failures = []  # Clear failures since we're tolerating them
        
        if non_critical_failures:
            # Pokud jsou všechny non-critical, může být CONTINUE
            # Ale pokud je nejednoznačnost v kritických, ROLLBACK
            ambiguous = len([vr for vr in validation_results if vr.passed]) > 0 and len(non_critical_failures) > 0
            if ambiguous:
                return Verdict.ROLLBACK, "Ambiguous validation results"
        
        # Pravidlo 3: Chybějící data → ROLLBACK
        # Zkontrolovat, zda máme všechny požadované validace
        required_validations = len(contract.validation_set)
        actual_validations = len(validation_results)
        
        if actual_validations < required_validations:
            return Verdict.ROLLBACK, f"Missing validations: {required_validations} required, {actual_validations} provided"
        
        # Pravidlo 4: PASS všech povinných checků → možnost FREEZE
        # P0.3: Rozlišit validace vs success criteria
        # - PASS validace + success criteria NESPLNĚNA → CONTINUE (ne ROLLBACK)
        # - PASS validace + success criteria SPLNĚNA → FREEZE
        
        # Zkontrolovat success criteria
        success_criteria_met = self._check_success_criteria(
            contract=contract,
            validation_results=validation_results
        )
        
        if not success_criteria_met:
            # P0.3: Validace prošly, ale success criteria ještě nejsou splněna → CONTINUE
            # Není to ROLLBACK, protože validace jsou OK, jen ještě nejsme hotoví
            return Verdict.CONTINUE, "All validations passed, but success criteria not yet met - continuing"
        
        # Všechny checky prošly + success criteria splněna → FREEZE
        return Verdict.FREEZE, "All validations passed, success criteria met"
    
    def _check_success_criteria(
        self,
        contract: Contract,
        validation_results: List[ValidationResult]
    ) -> bool:
        """
        Zkontrolovat success criteria
        
        Success criteria musí být splněna pro FREEZE.
        
        Podporuje 2 formáty:
        1. ContractV1 (nový): {"id", "description", "verification", "required"}
           - hledá ValidationResult.validation_id == verification
        2. Legacy (z testů): {"type", "validation_id", "value"}
           - hledá ValidationResult.validation_id == validation_id
           - porovnává expected = criterion["value"] vs actual = vr.evidence.get("value")
        """
        for criterion in contract.success_criteria:
            # Získat criterion jako dict (pokud je to dataclass, převést)
            if not isinstance(criterion, dict):
                if hasattr(criterion, '__dict__'):
                    criterion = criterion.__dict__
                else:
                    criterion = {"id": "unknown", "verification": ""}
            
            criterion_id = criterion.get("id", "unknown")
            
            # Formát 1: ContractV1 - má "verification"
            if "verification" in criterion:
                verification = criterion["verification"]
                if not verification:
                    logger.warning(f"[AURION_CORE] Success criterion {criterion_id} has empty verification")
                    return False
                
                # Najít relevantní validation result podle verification (validation_id)
                relevant_validation = None
                for vr in validation_results:
                    if vr.validation_id == verification:
                        relevant_validation = vr
                        break
                
                if not relevant_validation:
                    logger.warning(f"[AURION_CORE] Success criterion {criterion_id} has no validation result for verification '{verification}'")
                    return False
                
                if not relevant_validation.passed:
                    logger.warning(f"[AURION_CORE] Success criterion {criterion_id} failed (verification '{verification}' did not pass)")
                    return False
            
            # Formát 2: Legacy - má "validation_id" a "value"
            elif "validation_id" in criterion:
                validation_id = criterion["validation_id"]
                expected_value = criterion.get("value")
                
                if not validation_id:
                    logger.warning(f"[AURION_CORE] Success criterion {criterion_id} has empty validation_id")
                    return False
                
                # Najít relevantní validation result
                relevant_validation = None
                for vr in validation_results:
                    if vr.validation_id == validation_id:
                        relevant_validation = vr
                        break
                
                if not relevant_validation:
                    logger.warning(f"[AURION_CORE] Success criterion {criterion_id} has no validation result for validation_id '{validation_id}'")
                    return False
                
                # Pokud je očekávaná hodnota, porovnat s actual
                if expected_value is not None:
                    actual_value = relevant_validation.evidence.get("value")
                    if actual_value != expected_value:
                        logger.warning(
                            f"[AURION_CORE] Success criterion {criterion_id} value mismatch: "
                            f"expected {expected_value}, got {actual_value}"
                        )
                        return False
                
                # Také zkontrolovat, zda validace prošla
                if not relevant_validation.passed:
                    logger.warning(f"[AURION_CORE] Success criterion {criterion_id} failed (validation_id '{validation_id}' did not pass)")
                    return False
            
            else:
                # Neznámý formát
                logger.warning(f"[AURION_CORE] Success criterion {criterion_id} has unknown format (missing 'verification' or 'validation_id')")
                return False
        
        return True
    
    def start_run(
        self,
        run_id: str,
        contract: Contract,
        audit_log: Optional[AuditLogV1] = None
    ) -> CoreStateMachine:
        """
        Spustit nový běh (MINIMAL CORE: Contract Loader)
        
        Přechod: INIT → RUNNING
        
        Args:
            run_id: ID běhu
            contract: Kontrakt
            audit_log: Audit log (pokud None, vytvoří se nový)
        
        Returns:
            CoreStateMachine
        
        Raises:
            ValueError: Pokud kontrakt není validní
        """
        # Validace kontraktu
        if not self._validate_contract(contract):
            raise ValueError(f"[AURION_CORE] Invalid contract: {contract.contract_id}")
        
        # Vytvořit nebo použít audit log
        if audit_log is None:
            audit_log = AuditLogV1(self.project_root, run_id)
        self.audit_logs[run_id] = audit_log
        
        # Vytvořit state machine
        state_machine = CoreStateMachine(run_id=run_id)
        self.state_machines[run_id] = state_machine
        
        # Vypočítat hashe pro audit
        contract_hash = self._compute_hash(json.dumps(contract.to_dict(), sort_keys=True))
        initial_repo_hash = self._compute_hash(json.dumps({}, sort_keys=True))  # TODO: skutečný repo hash
        
        # Zaznamenat RUN_STARTED do auditu
        audit_log.record_run_started(
            contract_hash=contract_hash,
            initial_repo_hash=initial_repo_hash,
            limits={"max_iterations": 10}  # TODO: předat jako parametr
        )
        
        # Přechod: INIT → RUNNING
        state_machine.transition(
            to_state=CoreState.RUNNING,
            reason=f"Contract {contract.contract_id} loaded and validated"
        )
        
        logger.info(f"[AURION_CORE] Run {run_id} started: INIT → RUNNING")
        
        return state_machine
    
    def get_audit_log(self, run_id: str) -> Optional[AuditLogV1]:
        """
        Získat audit log pro běh
        
        Args:
            run_id: ID běhu
        
        Returns:
            AuditLogV1 nebo None, pokud neexistuje
        """
        return self.audit_logs.get(run_id)
    
    def _validate_contract(self, contract: Contract) -> bool:
        """
        Validovat kontrakt (MINIMAL CORE: Contract Loader)
        
        Kontrakt musí mít:
        - contract_id
        - invariants (může být prázdný, ale musí existovat)
        - success_criteria (může být prázdný, ale musí existovat)
        - validation_set (může být prázdný, ale musí existovat)
        """
        if not contract.contract_id:
            return False
        
        if contract.invariants is None:
            return False
        
        if contract.success_criteria is None:
            return False
        
        if contract.validation_set is None:
            return False
        
        return True
    
    def run_iteration(
        self,
        run_id: str,
        contract: Contract,
        repository_state: Dict[str, Any],
        validation_results: List[ValidationResult],
        runtime_signals: Optional[Dict[str, Any]] = None,
        iteration: int = 1
    ) -> CoreDecision:
        """
        Spustit jednu iteraci rozhodování (MINIMAL CORE: Decision Engine)
        
        Iterační model (autopilot):
        PLAN → APPLY → VALIDATE → DECIDE
        
        Stavy:
        - RUNNING → RUNNING: iterace pokračuje (CONTINUE)
        - RUNNING → ROLLBACK: fail / nejistota / chyba
        - RUNNING → FREEZE: všechny povinné validace OK
        
        Konec nastane, když:
        - FREEZE
        - ROLLBACK
        - dosažen limit iterací
        
        Args:
            run_id: ID běhu
            contract: Kontrakt
            repository_state: Stav repozitáře
            validation_results: Výsledky validací
            runtime_signals: Runtime signály
        
        Returns:
            CoreDecision
        
        Raises:
            ValueError: Pokud běh není v RUNNING stavu
        """
        # Získat state machine
        state_machine = self.state_machines.get(run_id)
        if not state_machine:
            raise ValueError(f"[AURION_CORE] Run {run_id} not started. Call start_run() first.")
        
        # Validace: musí být v RUNNING stavu
        if state_machine.get_state() != CoreState.RUNNING:
            raise ValueError(
                f"[AURION_CORE] Run {run_id} is in {state_machine.get_state().value} state, "
                f"cannot run iteration. Must be in RUNNING state."
            )
        
        # Získat audit log
        audit_log = self.audit_logs.get(run_id)
        if not audit_log:
            raise ValueError(f"[AURION_CORE] Run {run_id} has no audit log. Call start_run() first.")
        
        # ITERATION_STARTED už by měl být zaznamenán v AurionRunner před voláním run_iteration
        # Pokud není, zaznamenáme ho zde (pro backward compatibility)
        existing_iteration_started = any(
            e.type == AuditEventType.ITERATION_STARTED and e.iteration == iteration
            for e in audit_log.events
        )
        if not existing_iteration_started:
            audit_log.record_iteration_started(iteration=iteration)
        
        # Zaznamenat VALIDATION_STARTED a VALIDATION_RESULT pro každou validaci
        for vr in validation_results:
            audit_log.record_validation_started(validation_id=vr.validation_id)
            status = "PASS" if vr.passed else "FAIL"
            audit_log.record_validation_result(
                validation_id=vr.validation_id,
                status=status,
                evidence_pointer=json.dumps(vr.evidence) if vr.evidence else None
            )
        
        # FORBIDDEN LIST: Skip validací = automatický FAIL
        skipped_validations = self._detect_skipped_validations(contract, validation_results)
        if skipped_validations:
            logger.error(f"[AURION_CORE] FORBIDDEN: Skipped validations detected - automatic ROLLBACK")
            
            # Vytvořit syntetické VALIDATION_RESULT eventy pro každou chybějící validaci
            # (aby audit invariant platil: DECISION_MADE musí mít VALIDATION_RESULT)
            for validation_def in contract.validation_set:
                validation_id = validation_def.get("id") or validation_def.get("validation_id")
                if validation_id:
                    found = any(vr.validation_id == validation_id for vr in validation_results)
                    if not found:
                        # Zaznamenat VALIDATION_STARTED
                        audit_log.record_validation_started(validation_id=validation_id)
                        # Zaznamenat VALIDATION_RESULT s status="UNKNOWN" (skipped)
                        audit_log.record_validation_result(
                            validation_id=validation_id,
                            status="UNKNOWN",
                            runtime_duration=0.0,
                            raw_output_hash=None,
                            evidence_pointer=json.dumps({"skipped": True, "reason": "FORBIDDEN: Validation was skipped"})
                        )
                        # Vytvořit syntetický ValidationResult pro decision
                        skipped_vr = create_validation_result(
                            validation_id=validation_id,
                            validation_type=validation_def.get("type", "runtime"),
                            passed=False,
                            evidence={"skipped": True, "reason": "FORBIDDEN: Validation was skipped"},
                            error="FORBIDDEN: Validation was skipped"
                        )
                        validation_results.append(skipped_vr)
            
            decision = CoreDecision(
                decision_id=f"decision_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}",
                verdict=Verdict.ROLLBACK,
                contract_id=contract.contract_id,
                validation_results=validation_results,
                reasoning="FORBIDDEN: Skipped validations detected",
                timestamp=datetime.now().isoformat() + "Z"
            )
            state_machine.transition(
                to_state=CoreState.ROLLBACK,
                reason="Skipped validations detected (FORBIDDEN)",
                decision_id=decision.decision_id
            )
            # Zaznamenat DECISION_MADE do auditu (nyní už máme VALIDATION_RESULT eventy)
            self._record_decision_to_audit(audit_log, decision, iteration)
            return decision
        
        # AXIOM 1: Realita > Plán
        # Validace mají vyšší autoritu než kontrakt
        
        decision = self.evaluate_contract(
            contract=contract,
            repository_state=repository_state,
            validation_results=validation_results,
            runtime_signals=runtime_signals
        )
        
        # State machine přechod podle verdiktu
        if decision.verdict == Verdict.CONTINUE:
            # RUNNING → RUNNING: iterace pokračuje
            state_machine.transition(
                to_state=CoreState.RUNNING,
                reason="Iteration continues",
                decision_id=decision.decision_id
            )
        elif decision.verdict == Verdict.ROLLBACK:
            # RUNNING → ROLLBACK: fail / nejistota / chyba
            state_machine.transition(
                to_state=CoreState.ROLLBACK,
                reason=decision.reasoning,
                decision_id=decision.decision_id
            )
        elif decision.verdict == Verdict.FREEZE:
            # RUNNING → FREEZE: všechny povinné validace OK
            state_machine.transition(
                to_state=CoreState.FREEZE,
                reason=decision.reasoning,
                decision_id=decision.decision_id
            )
        
        # AXIOM 4: Historie je kompletní
        # Zaznamenat DECISION_MADE do auditu (jediný zdroj pravdy)
        self._record_decision_to_audit(audit_log, decision, iteration)
        
        return decision
    
    def _detect_skipped_validations(
        self,
        contract: Contract,
        validation_results: List[ValidationResult]
    ) -> bool:
        """
        Detekovat přeskočené validace (FORBIDDEN LIST)
        
        ❌ Skip validací = automatický FAIL
        
        Žádné:
        - "testy už běžely"
        - "to je jen refactor"
        - "tentokrát to přeskočíme"
        
        Returns:
            True pokud jsou detekovány přeskočené validace
        """
        # Zkontrolovat, zda máme všechny požadované validace
        required_count = len(contract.validation_set)
        actual_count = len(validation_results)
        
        if actual_count < required_count:
            logger.warning(
                f"[AURION_CORE] Skipped validations detected: "
                f"{required_count} required, {actual_count} provided"
            )
            return True
        
        # Zkontrolovat, zda všechny validace mají výsledek (nejsou skipped)
        for validation_def in contract.validation_set:
            validation_id = validation_def.get("id") or validation_def.get("validation_id")
            if validation_id:
                found = any(vr.validation_id == validation_id for vr in validation_results)
                if not found:
                    logger.warning(
                        f"[AURION_CORE] Skipped validation detected: {validation_id}"
                    )
                    return True
        
        return False
    
    def terminate_run(
        self,
        run_id: str,
        decision: CoreDecision,
        repository_state: Dict[str, Any],
        snapshot: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Ukončit běh (MINIMAL CORE: Rollback Executor / Freeze Executor)
        
        Přechody:
        - ROLLBACK → TERMINATED: rollback hotov
        - FREEZE → TERMINATED: freeze hotov
        
        Args:
            run_id: ID běhu
            decision: Rozhodnutí s verdiktem
            repository_state: Aktuální stav repozitáře
            snapshot: Snapshot pro rollback (pokud je k dispozici)
        
        Returns:
            Výsledek enforcement
        
        Raises:
            ValueError: Pokud běh není v ROLLBACK nebo FREEZE stavu
        """
        state_machine = self.state_machines.get(run_id)
        if not state_machine:
            raise ValueError(f"[AURION_CORE] Run {run_id} not found")
        
        audit_log = self.audit_logs.get(run_id)
        if not audit_log:
            raise ValueError(f"[AURION_CORE] Run {run_id} has no audit log")
        
        current_state = state_machine.get_state()
        
        if current_state == CoreState.ROLLBACK:
            # ROLLBACK → TERMINATED
            result = self._enforce_rollback(decision, snapshot)
            state_machine.transition(
                to_state=CoreState.TERMINATED,
                reason="Rollback completed",
                decision_id=decision.decision_id
            )
            # Zaznamenat RUN_TERMINATED do auditu
            final_repo_hash = self._compute_hash(json.dumps(repository_state, sort_keys=True))
            audit_log.record_run_terminated(
                verdict="ROLLBACK",
                reason_summary=decision.reasoning,
                final_repo_hash=final_repo_hash
            )
            return result
        elif current_state == CoreState.FREEZE:
            # FREEZE → TERMINATED
            result = self._enforce_freeze(decision, repository_state)
            state_machine.transition(
                to_state=CoreState.TERMINATED,
                reason="Freeze completed",
                decision_id=decision.decision_id
            )
            # Zaznamenat RUN_TERMINATED do auditu
            final_repo_hash = self._compute_hash(json.dumps(repository_state, sort_keys=True))
            audit_log.record_run_terminated(
                verdict="FREEZE",
                reason_summary=decision.reasoning,
                final_repo_hash=final_repo_hash
            )
            return result
        else:
            raise ValueError(
                f"[AURION_CORE] Cannot terminate run {run_id} from {current_state.value} state. "
                f"Must be in ROLLBACK or FREEZE state."
            )
    
    def enforce_verdict(
        self,
        decision: CoreDecision,
        repository_state: Dict[str, Any],
        snapshot: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Vynutit verdikt - FREEZE nebo ROLLBACK
        
        FREEZE: Vytvoření "gold" stavu, referenční základna
        ROLLBACK: Automatický, plně auditovaný, rychlý
        
        Args:
            decision: Rozhodnutí AURION CORE
            repository_state: Aktuální stav repozitáře
            snapshot: Snapshot pro rollback (pokud je k dispozici)
        
        Returns:
            {
                "verdict": "FREEZE" | "ROLLBACK",
                "success": bool,
                "reason": str,
                "freeze_id": Optional[str],  # Pro FREEZE
                "rollback_result": Optional[Dict[str, Any]]  # Pro ROLLBACK
            }
        """
        if decision.verdict == Verdict.FREEZE:
            return self._enforce_freeze(decision, repository_state)
        elif decision.verdict == Verdict.ROLLBACK:
            return self._enforce_rollback(decision, snapshot)
        else:
            # CONTINUE - nic nedělat
            return {
                "verdict": "CONTINUE",
                "success": True,
                "reason": "Continue to next iteration"
            }
    
    def _enforce_freeze(
        self,
        decision: CoreDecision,
        repository_state: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        FREEZE - Vytvoření "gold" stavu
        
        Freeze:
        - není merge
        - není release
        - je důvěryhodný bod reality
        
        Používá injected freeze_provider (dependency injection).
        """
        result = self.freeze_provider.freeze(
            decision=decision,
            project_root=self.project_root,
            audit=None  # TODO: Předat audit, pokud je k dispozici
        )
        
        # Přidat verdict pro kompatibilitu
        result["verdict"] = "FREEZE"
        if "freeze_id" in result:
            # freeze_id už je v resultu
            pass
        else:
            result["freeze_id"] = f"freeze_{decision.decision_id}"
        
        return result
    
    def _enforce_rollback(
        self,
        decision: CoreDecision,
        snapshot: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        ROLLBACK - Bezpečnostní brzda
        
        Rollback:
        - je automatický
        - je plně auditovaný
        - je rychlý
        - nesmí být volitelný
        
        Pokud rollback selže → raise RuntimeError (kritická chyba systému).
        
        Používá injected rollback_provider (dependency injection).
        """
        try:
            result = self.rollback_provider.rollback(
                decision=decision,
                project_root=self.project_root,
                audit=None,  # TODO: Předat audit, pokud je k dispozici
                snapshot=snapshot
            )
            
            # Přidat verdict pro kompatibilitu
            result["verdict"] = "ROLLBACK"
            if "rollback_id" in result:
                result["rollback_result"] = {"rollback_id": result["rollback_id"]}
            else:
                result["rollback_id"] = f"rollback_{decision.decision_id}"
                result["rollback_result"] = {"rollback_id": result["rollback_id"]}
            
            return result
        except RuntimeError as e:
            # Rollback selhal = kritická chyba systému
            logger.error(f"[AURION_CORE] CRITICAL: Rollback failed: {e}")
            # Re-raise jako RuntimeError (hard fail)
            raise
        except Exception as e:
            # Jakákoliv jiná chyba = kritická chyba systému
            logger.exception(f"[AURION_CORE] CRITICAL: Rollback exception: {e}")
            raise RuntimeError(f"[AURION_CORE] CRITICAL: Rollback exception - {str(e)}") from e
    
    def _record_decision_to_audit(
        self,
        audit_log: AuditLogV1,
        decision: CoreDecision,
        iteration: int
    ):
        """
        Zaznamenat rozhodnutí do auditu (jediný zdroj pravdy)
        
        AXIOM 4: Historie je kompletní
        - Každý krok
        - Každé rozhodnutí
        - Každý důvod
        
        DEPRECATED: _record_decision() - používá se jen AuditLogV1
        """
        # Zaznamenat DECISION_MADE do auditu
        audit_log.record_decision_made(
            verdict=decision.verdict.value,
            decision_id=decision.decision_id,
            reasoning=decision.reasoning,
            contract_id=decision.contract_id,
            validation_summary={
                "total": len(decision.validation_results),
                "passed": sum(1 for vr in decision.validation_results if vr.passed),
                "failed": sum(1 for vr in decision.validation_results if not vr.passed)
            },
            repository_state_hash=decision.repository_state_hash or None,
            input_hash=decision.input_hash or None
        )
    
    def _compute_hash(self, data: str) -> str:
        """Vypočítat hash pro reprodukovatelnost (AXIOM 3)"""
        return hashlib.sha256(data.encode()).hexdigest()
    
    def load_run_history(self, run_id: str) -> Optional[Dict[str, Any]]:
        """
        Načíst historii běhu z auditu (AuditLogV1 je jediný zdroj pravdy)
        
        DEPRECATED: Tato metoda je zachována pro kompatibilitu.
        Použij audit_log.load_from_file() přímo.
        
        Args:
            run_id: ID běhu
        
        Returns:
            Historie běhu z auditu nebo None, pokud neexistuje
        """
        audit_log = self.audit_logs.get(run_id)
        if audit_log is None:
            # Zkusit načíst z disku
            audit_log = AuditLogV1(self.project_root, run_id)
            if not audit_log.audit_file.exists():
                return None
        
        # Načíst eventy z auditu
        events = audit_log.load_from_file()
        if not events:
            return None
        
        # Vytvořit historii z auditu
        history = {
            "run_id": run_id,
            "events": [e.to_dict() for e in events],
            "decisions": [
                e.payload for e in events
                if e.type == AuditEventType.DECISION_MADE
            ],
            "iterations": len([
                e for e in events
                if e.type == AuditEventType.ITERATION_STARTED
            ])
        }
        
        # Přidat state machine historii, pokud existuje
        state_machine = self.state_machines.get(run_id)
        if state_machine:
            history["state_machine"] = state_machine.to_dict()
        
        return history
    
    def get_state_machine(self, run_id: str) -> Optional[CoreStateMachine]:
        """
        Získat state machine pro běh
        
        Args:
            run_id: ID běhu
        
        Returns:
            CoreStateMachine nebo None, pokud neexistuje
        """
        return self.state_machines.get(run_id)
    
    def _check_determinism(
        self,
        contract: Contract,
        repository_state: Dict[str, Any],
        validation_results: List[ValidationResult],
        previous_decision: Optional[CoreDecision]
    ) -> bool:
        """
        Zkontrolovat determinismus (AXIOM 3)
        
        Stejný stav + stejný kontrakt → stejný výsledek
        
        Pokud ne: CORE JE ROZBITÝ
        """
        if previous_decision is None:
            return True  # První rozhodnutí, nemáme s čím porovnat
        
        # Vypočítat hash vstupů pro aktuální rozhodnutí
        input_data = {
            "contract": contract.to_dict(),
            "repository_state": repository_state,
            "validation_results": [vr.to_dict() for vr in validation_results]
        }
        current_hash = self._compute_hash(json.dumps(input_data, sort_keys=True))
        
        # Porovnat s předchozím rozhodnutím
        if previous_decision.input_hash and previous_decision.input_hash != current_hash:
            # Různé vstupy → různé výsledky jsou OK
            return True
        
        # Stejné vstupy → musí být stejný verdikt
        if previous_decision.input_hash == current_hash:
            # TODO: Porovnat verdikty (ale to vyžaduje, abychom měli předchozí rozhodnutí)
            # Pro teď jen logujeme
            logger.debug(f"[AURION_CORE] Determinism check: same inputs, verifying same verdict")
        
        return True


def create_contract(
    contract_id: str,
    invariants: List[Dict[str, Any]],
    success_criteria: List[Dict[str, Any]],
    validation_set: List[Dict[str, Any]]
) -> Contract:
    """
    Vytvořit kontrakt
    
    Bez kontraktu nelze běh spustit (POSVÁTNÉ).
    
    Args:
        contract_id: ID kontraktu
        invariants: Co se nesmí rozbít
        success_criteria: Co musí platit
        validation_set: Testy / checky / runtime důkazy
    
    Returns:
        Contract
    """
    return Contract(
        contract_id=contract_id,
        invariants=invariants,
        success_criteria=success_criteria,
        validation_set=validation_set,
        created_at=datetime.now().isoformat() + "Z"
    )


def create_validation_result(
    validation_id: str,
    validation_type: str,
    passed: bool,
    evidence: Dict[str, Any],
    error: Optional[str] = None
) -> ValidationResult:
    """
    Vytvořit výsledek validace
    
    Args:
        validation_id: ID validace
        validation_type: Typ validace ("test", "invariant", "success_criteria", "runtime")
        passed: Zda validace prošla
        evidence: Důkazy
        error: Chybová zpráva (pokud failed)
    
    Returns:
        ValidationResult
    """
    return ValidationResult(
        validation_id=validation_id,
        validation_type=validation_type,
        passed=passed,
        evidence=evidence,
        error=error,
        timestamp=datetime.now().isoformat() + "Z"
    )

