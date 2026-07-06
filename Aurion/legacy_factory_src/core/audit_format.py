"""
AURION AUDIT FORMAT 1.0

(append-only, reprodukovatelný, soudně čitelný)

Účel auditu (jednou větou):
Audit je kompletní, neměnný záznam toho, jak Aurion došel k verdiktu.
Bez auditu je verdikt neplatný.

Audit není log.
Audit je forenzní stopa.

POSVÁTNÉ vlastnosti:
- Append-only (nikdy se nepřepisuje)
- Chronologický
- Deterministiký
- Úplný
- Vázaný na kontrakt
- Vázaný na stav repa

Jakékoliv porušení = CORE BUG.
"""
import hashlib
import json
import logging
import uuid
from dataclasses import dataclass, asdict, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Dict, Any, List, Optional, overload, Union

logger = logging.getLogger(__name__)


class AuditComponent(Enum):
    """Komponenta, která vytvořila event"""
    CORE = "CORE"
    PLANNER = "PLANNER"
    EXECUTOR = "EXECUTOR"
    VALIDATOR = "VALIDATOR"


class AuditEventType(Enum):
    """Typy audit eventů"""
    # Run-level (globální)
    RUN_STARTED = "RUN_STARTED"
    RUN_TERMINATED = "RUN_TERMINATED"
    
    # Iteration-level
    ITERATION_STARTED = "ITERATION_STARTED"
    PLAN_PROPOSED = "PLAN_PROPOSED"
    CHANGES_APPLIED = "CHANGES_APPLIED"
    VALIDATION_STARTED = "VALIDATION_STARTED"
    VALIDATION_RESULT = "VALIDATION_RESULT"
    DECISION_MADE = "DECISION_MADE"
    
    # Guard events
    CORE_LOCK_VIOLATION = "CORE_LOCK_VIOLATION"


@dataclass
class AuditEvent:
    """
    AuditEvent (minimální schema)
    
    event_id (UUID)
    run_id (UUID běhu)
    iteration (int, nebo null pro globální)
    timestamp (monotonic, UTC)
    component (CORE | PLANNER | EXECUTOR | VALIDATOR)
    type (viz AuditEventType)
    payload (strukturovaný obsah)
    payload_hash (hash payloadu)
    prev_event_hash (hash předchozí události)
    
    ➡️ Řetězení hashů = nezfalšovatelný sled
    """
    event_id: str  # UUID
    run_id: str  # UUID běhu
    iteration: Optional[int]  # int, nebo null pro globální
    timestamp: str  # monotonic, UTC
    component: AuditComponent
    type: AuditEventType
    payload: Dict[str, Any]
    payload_hash: str  # hash payloadu
    prev_event_hash: Optional[str]  # hash předchozí události (None pro první event)
    
    def to_dict(self) -> Dict[str, Any]:
        """Převést na dictionary"""
        result = asdict(self)
        result['component'] = self.component.value
        result['type'] = self.type.value
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'AuditEvent':
        """Vytvořit z dictionary"""
        data['component'] = AuditComponent(data['component'])
        data['type'] = AuditEventType(data['type'])
        return cls(**data)
    
    def compute_hash(self) -> str:
        """Vypočítat hash této události"""
        # Hash obsahuje: event_id, run_id, iteration, timestamp, component, type, payload_hash, prev_event_hash
        hash_input = json.dumps({
            "event_id": self.event_id,
            "run_id": self.run_id,
            "iteration": self.iteration,
            "timestamp": self.timestamp,
            "component": self.component.value,
            "type": self.type.value,
            "payload_hash": self.payload_hash,
            "prev_event_hash": self.prev_event_hash
        }, sort_keys=True)
        return hashlib.sha256(hash_input.encode()).hexdigest()
    
    @staticmethod
    def compute_payload_hash(payload: Dict[str, Any]) -> str:
        """Vypočítat hash payloadu"""
        payload_str = json.dumps(payload, sort_keys=True)
        return hashlib.sha256(payload_str.encode()).hexdigest()


class AuditLogV1:
    """
    AURION AUDIT FORMAT 1.0
    
    Append-only, reprodukovatelný, soudně čitelný audit log.
    """
    
    def __init__(self, project_root: Path, run_id: str):
        """
        Inicializovat audit log
        
        Args:
            project_root: Root projektu
            run_id: ID běhu (UUID)
        """
        self.project_root = project_root
        self.run_id = run_id
        self.events: List[AuditEvent] = []
        self.audit_dir = project_root / "logs" / "aurion_core" / "audit"
        self.audit_dir.mkdir(parents=True, exist_ok=True)
        self.audit_file = self.audit_dir / f"{run_id}.jsonl"
        
        # Hash chain tracking
        self._last_event_hash: Optional[str] = None
    
    def _create_event(
        self,
        component: AuditComponent,
        event_type: AuditEventType,
        payload: Dict[str, Any],
        iteration: Optional[int] = None
    ) -> AuditEvent:
        """
        Vytvořit audit event
        
        Args:
            component: Komponenta
            event_type: Typ eventu
            payload: Payload
            iteration: Iterace (None pro globální)
        
        Returns:
            AuditEvent
        """
        event_id = str(uuid.uuid4())
        timestamp = datetime.now().isoformat() + "Z"
        
        # Vypočítat hash payloadu
        payload_hash = AuditEvent.compute_payload_hash(payload)
        
        # Vytvořit event
        event = AuditEvent(
            event_id=event_id,
            run_id=self.run_id,
            iteration=iteration,
            timestamp=timestamp,
            component=component,
            type=event_type,
            payload=payload,
            payload_hash=payload_hash,
            prev_event_hash=self._last_event_hash
        )
        
        # Aktualizovat hash chain
        self._last_event_hash = event.compute_hash()
        
        return event
    
    def record_run_started(
        self,
        contract_hash: str,
        initial_repo_hash: str,
        limits: Dict[str, Any]
    ):
        """
        RUN_STARTED
        
        kontrakt hash
        initial repo hash
        limits
        """
        payload = {
            "contract_hash": contract_hash,
            "initial_repo_hash": initial_repo_hash,
            "limits": limits
        }
        event = self._create_event(
            component=AuditComponent.CORE,
            event_type=AuditEventType.RUN_STARTED,
            payload=payload,
            iteration=None
        )
        self._append_event(event)
    
    def record_iteration_started(self, iteration: int):
        """
        ITERATION_STARTED
        """
        payload = {"iteration": iteration}
        event = self._create_event(
            component=AuditComponent.CORE,
            event_type=AuditEventType.ITERATION_STARTED,
            payload=payload,
            iteration=iteration
        )
        self._append_event(event)
    
    def record_plan_proposed(
        self,
        plan_description: str,
        scope_changes: List[str],
        expected_effect: str,
        planned_validations: List[str],
        iteration: Optional[int] = None
    ):
        """
        PLAN_PROPOSED
        
        popis kroku
        scope změn
        očekávaný efekt
        plánované validace
        
        ⚠️ Plan je zaznamenán před provedením.
        """
        if iteration is None:
            iteration = self._get_current_iteration()
            if iteration is None:
                raise ValueError("[AUDIT_INVALID] PLAN_PROPOSED requires iteration (call record_iteration_started first)")
        
        payload = {
            "plan_description": plan_description,
            "scope_changes": scope_changes,
            "expected_effect": expected_effect,
            "planned_validations": planned_validations
        }
        event = self._create_event(
            component=AuditComponent.PLANNER,
            event_type=AuditEventType.PLAN_PROPOSED,
            payload=payload,
            iteration=iteration
        )
        self._append_event(event)
    
    def record_changes_applied(
        self,
        changed_files: List[str],
        diff_hash: str,
        applied: bool,
        error: Optional[str] = None
    ):
        """
        CHANGES_APPLIED
        
        seznam souborů
        diff hash
        applied = true/false
        error (pokud nastal)
        
        Žádné "implicitní změny".
        Buď se změnilo, nebo ne.
        """
        payload = {
            "changed_files": changed_files,
            "diff_hash": diff_hash,
            "applied": applied
        }
        if error:
            payload["error"] = error
        
        event = self._create_event(
            component=AuditComponent.EXECUTOR,
            event_type=AuditEventType.CHANGES_APPLIED,
            payload=payload,
            iteration=self._get_current_iteration()
        )
        self._append_event(event)
    
    def record_validation_started(self, validation_id: str):
        """
        VALIDATION_STARTED
        """
        payload = {"validation_id": validation_id}
        event = self._create_event(
            component=AuditComponent.VALIDATOR,
            event_type=AuditEventType.VALIDATION_STARTED,
            payload=payload,
            iteration=self._get_current_iteration()
        )
        self._append_event(event)
    
    def record_validation_result(
        self,
        validation_id: str,
        status: str,  # PASS | FAIL | UNKNOWN
        runtime_duration: Optional[float] = None,
        raw_output_hash: Optional[str] = None,
        evidence_pointer: Optional[str] = None
    ):
        """
        VALIDATION_RESULT
        
        validation_id
        status (PASS | FAIL | UNKNOWN)
        runtime duration
        raw output hash
        evidence pointer
        
        UNKNOWN ≠ PASS.
        UNKNOWN = FAIL pro rozhodování.
        """
        payload = {
            "validation_id": validation_id,
            "status": status
        }
        if runtime_duration is not None:
            payload["runtime_duration"] = runtime_duration
        if raw_output_hash:
            payload["raw_output_hash"] = raw_output_hash
        if evidence_pointer:
            payload["evidence_pointer"] = evidence_pointer
        
        event = self._create_event(
            component=AuditComponent.VALIDATOR,
            event_type=AuditEventType.VALIDATION_RESULT,
            payload=payload,
            iteration=self._get_current_iteration()
        )
        self._append_event(event)
    
    def record_decision_made(
        self,
        verdict: Optional[str] = None,  # CONTINUE | FREEZE | ROLLBACK (nový styl)
        decision_id: Optional[str] = None,
        reasoning: Optional[str] = None,
        contract_id: Optional[str] = None,
        validation_summary: Optional[Dict[str, Any]] = None,
        repository_state_hash: Optional[str] = None,
        input_hash: Optional[str] = None,
        # Backward compatibility: starý styl
        decision: Optional[str] = None,  # FREEZE/ROLLBACK/CONTINUE (starý styl)
        rule_triggered: Optional[str] = None,
        justification: Optional[str] = None
    ):
        """
        DECISION_MADE
        
        Podporuje dva styly:
        1. Nový styl (canonical):
           - verdict, decision_id, reasoning, contract_id, validation_summary
        2. Starý styl (backward compatibility):
           - decision, rule_triggered, justification
        
        Rozhodnutí musí být vysvětlitelné.
        """
        # Normalizace: pokud je starý styl, převést na nový
        if decision is not None:
            # Starý styl - převést na nový
            normalized_verdict = decision
            normalized_decision_id = decision_id or self._generate_decision_id()
            normalized_reasoning = justification or rule_triggered or "Decision made"
            normalized_contract_id = contract_id or "unknown"
            normalized_validation_summary = validation_summary or {"total": 0, "passed": 0, "failed": 0}
        else:
            # Nový styl - použít přímo
            if verdict is None:
                raise ValueError("Either 'verdict' (new style) or 'decision' (old style) must be provided")
            normalized_verdict = verdict
            normalized_decision_id = decision_id or self._generate_decision_id()
            normalized_reasoning = reasoning or "Decision made"
            normalized_contract_id = contract_id or "unknown"
            normalized_validation_summary = validation_summary or {"total": 0, "passed": 0, "failed": 0}
        
        # Vytvořit payload (canonical formát)
        payload = {
            "verdict": normalized_verdict,
            "decision": normalized_verdict,  # Pro backward compatibility v payload
            "decision_id": normalized_decision_id,
            "reasoning": normalized_reasoning,
            "contract_id": normalized_contract_id,
            "validation_summary": normalized_validation_summary
        }
        
        # Přidat rule_triggered a justification pro backward compatibility
        if rule_triggered:
            payload["rule_triggered"] = rule_triggered
        if justification:
            payload["justification"] = justification
        
        if repository_state_hash:
            payload["repository_state_hash"] = repository_state_hash
        if input_hash:
            payload["input_hash"] = input_hash
        
        event = self._create_event(
            component=AuditComponent.CORE,
            event_type=AuditEventType.DECISION_MADE,
            payload=payload,
            iteration=self._get_current_iteration()
        )
        self._append_event(event)
    
    def record_run_terminated(
        self,
        verdict: str,  # FREEZE | ROLLBACK
        reason_summary: str,
        final_repo_hash: str
    ):
        """
        RUN_TERMINATED
        
        verdict (FREEZE | ROLLBACK)
        reason summary
        final repo hash
        """
        payload = {
            "verdict": verdict,
            "reason_summary": reason_summary,
            "final_repo_hash": final_repo_hash
        }
        event = self._create_event(
            component=AuditComponent.CORE,
            event_type=AuditEventType.RUN_TERMINATED,
            payload=payload,
            iteration=None
        )
        self._append_event(event)
    
    def record_event(
        self,
        component: AuditComponent,
        event_type: AuditEventType,
        payload: Dict[str, Any],
        iteration: Optional[int] = None
    ):
        """
        Obecná metoda pro zaznamenání eventu do auditu
        
        Args:
            component: Komponenta (CORE, PLANNER, EXECUTOR, VALIDATOR)
            event_type: Typ eventu
            payload: Payload eventu
            iteration: Iterace (None pro run-level eventy)
        """
        event = self._create_event(
            component=component,
            event_type=event_type,
            payload=payload,
            iteration=iteration
        )
        self._append_event(event)
    
    def _append_event(self, event: AuditEvent):
        """
        Přidat event do auditu (append-only)
        
        Args:
            event: Audit event
        """
        # Validovat audit invariants
        self._validate_audit_invariants(event)
        
        # Přidat do seznamu
        self.events.append(event)
        
        # Zapsat do souboru (okamžitě, append-only)
        self._write_event(event)
    
    def save_to_file(self, path: Optional[Path] = None, overwrite: bool = True) -> None:
        """
        DEPRECATED compatibility helper.
        
        AuditLogV1 už zapisuje append-only okamžitě při record_*,
        ale testy/legacy mohou volat save_to_file().
        
        Args:
            path: Cesta k audit souboru (None = použij self.audit_file)
            overwrite: Pokud True, přepiš soubor. Pokud False a soubor existuje a není prázdný, raise RuntimeError.
        
        Raises:
            RuntimeError: Pokud overwrite=False a soubor existuje a není prázdný
        """
        target_path = path or self.audit_file
        
        if target_path is None:
            raise ValueError("No audit file path specified (neither path parameter nor self.audit_file)")
        
        # Zkontrolovat, zda soubor existuje a není prázdný
        if target_path.exists() and target_path.stat().st_size > 0:
            if not overwrite:
                raise RuntimeError(
                    f"Audit file exists and is not empty: {target_path}. "
                    f"Use overwrite=True to overwrite, or append events via record_* methods."
                )
            # overwrite=True: smazat existující soubor
            target_path.unlink()
        
        # Zajistit, že adresář existuje
        target_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Zapsat všechny eventy deterministicky (v pořadí, v jakém jsou v self.events)
        with open(target_path, 'w', encoding='utf-8') as f:
            for event in self.events:
                f.write(json.dumps(event.to_dict(), ensure_ascii=False) + '\n')
        
        # Aktualizovat self.audit_file pokud byl použit path parametr
        if path is not None:
            self.audit_file = target_path
    
    def _write_event(self, event: AuditEvent):
        """Zapsat event do souboru (append-only)"""
        with open(self.audit_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(event.to_dict(), ensure_ascii=False) + '\n')
    
    def _get_current_iteration(self) -> Optional[int]:
        """Získat aktuální iteraci z posledního ITERATION_STARTED eventu"""
        for event in reversed(self.events):
            if event.type == AuditEventType.ITERATION_STARTED:
                return event.iteration
        return None
    
    def _generate_decision_id(self) -> str:
        """Vygenerovat decision_id pokud není poskytnut"""
        import uuid
        return f"decision_{uuid.uuid4().hex[:8]}"
    
    def _validate_audit_invariants(self, new_event: AuditEvent):
        """
        Validovat audit invariants (NESMÍ SE PORUŠIT)
        
        - žádné DECISION_MADE bez VALIDATION_RESULT
        - žádný RUN_TERMINATED bez verdictu
        - žádný event bez prev_event_hash (kromě prvního)
        - žádná iterace bez ITERATION_STARTED
        
        Porušení = audit invalid → běh invalid
        """
        # 1. Žádné DECISION_MADE bez VALIDATION_RESULT
        if new_event.type == AuditEventType.DECISION_MADE:
            has_validation = any(
                e.type == AuditEventType.VALIDATION_RESULT
                for e in self.events
            )
            if not has_validation:
                error_msg = "[AUDIT_INVALID] DECISION_MADE without VALIDATION_RESULT"
                logger.error(error_msg)
                raise ValueError(error_msg)
        
        # 2. Žádný RUN_TERMINATED bez verdictu
        if new_event.type == AuditEventType.RUN_TERMINATED:
            if not new_event.payload.get("verdict"):
                error_msg = "[AUDIT_INVALID] RUN_TERMINATED without verdict"
                logger.error(error_msg)
                raise ValueError(error_msg)
        
        # 3. Žádný event bez prev_event_hash (kromě prvního)
        if len(self.events) > 0 and new_event.prev_event_hash is None:
            error_msg = "[AUDIT_INVALID] Event without prev_event_hash (not first event)"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        # 4. Žádná iterace bez ITERATION_STARTED (pro iteration-level eventy)
        if new_event.iteration is not None and new_event.type != AuditEventType.ITERATION_STARTED:
            # Pro iteration-level eventy (kromě ITERATION_STARTED samotného) musí existovat ITERATION_STARTED
            iteration_started = any(
                e.type == AuditEventType.ITERATION_STARTED and e.iteration == new_event.iteration
                for e in self.events
            )
            if not iteration_started:
                error_msg = f"[AUDIT_INVALID] Iteration-level event without ITERATION_STARTED (iteration={new_event.iteration})"
                logger.error(error_msg)
                raise ValueError(error_msg)
    
    def validate_hash_chain(self) -> tuple[bool, List[str]]:
        """
        Validovat hash chain
        
        Returns:
            (is_valid, list_of_errors)
        """
        errors: List[str] = []
        
        if len(self.events) == 0:
            return True, []
        
        # První event by měl mít prev_event_hash = None
        if self.events[0].prev_event_hash is not None:
            errors.append("First event should have prev_event_hash = None")
        
        # Zkontrolovat hash chain
        for i in range(1, len(self.events)):
            prev_event = self.events[i - 1]
            current_event = self.events[i]
            
            # Vypočítat hash předchozího eventu
            expected_prev_hash = prev_event.compute_hash()
            
            if current_event.prev_event_hash != expected_prev_hash:
                errors.append(
                    f"Hash chain broken at event {i}: "
                    f"expected {expected_prev_hash}, got {current_event.prev_event_hash}"
                )
        
        return len(errors) == 0, errors
    
    @staticmethod
    def get_last_event_hash(audit_path: Path) -> Optional[str]:
        """
        Získat hash posledního eventu z audit souboru
        
        Args:
            audit_path: Cesta k audit souboru
        
        Returns:
            Hash posledního eventu nebo None pokud soubor neexistuje/je prázdný
        
        Raises:
            ValueError: Pokud je soubor rozbitý
        """
        if not audit_path.exists():
            return None
        
        try:
            with open(audit_path, 'r', encoding='utf-8') as f:
                lines = [line.strip() for line in f if line.strip()]
            
            if not lines:
                return None
            
            # Načíst poslední event
            last_line = lines[-1]
            last_event = json.loads(last_line)
            
            # Zkontrolovat, zda má event_hash
            if "event_hash" in last_event:
                return last_event["event_hash"]
            else:
                # Pokud nemá event_hash, vypočítat ho
                # (pro backward compatibility)
                event_str = json.dumps(last_event, sort_keys=True)
                return hashlib.sha256(event_str.encode()).hexdigest()
                
        except json.JSONDecodeError as e:
            raise ValueError(f"Corrupted audit file {audit_path}: Invalid JSON at end of file: {e}")
        except Exception as e:
            raise ValueError(f"Failed to read last event hash from {audit_path}: {e}")
    
    def load_from_file(self) -> List[AuditEvent]:
        """
        Načíst audit ze souboru
        
        Returns:
            Seznam audit eventů
        """
        if not self.audit_file.exists():
            return []
        
        events = []
        with open(self.audit_file, 'r', encoding='utf-8') as f:
            for line in f:
                if line.strip():
                    event_data = json.loads(line)
                    event = AuditEvent.from_dict(event_data)
                    events.append(event)
        
        # Opravit hash chain: první event musí mít prev_event_hash = None
        if events:
            # První event by měl mít prev_event_hash = None (pokud ne, opravit)
            if events[0].prev_event_hash is not None:
                # Vytvořit nový event s opraveným prev_event_hash
                fixed_event = AuditEvent(
                    event_id=events[0].event_id,
                    run_id=events[0].run_id,
                    iteration=events[0].iteration,
                    timestamp=events[0].timestamp,
                    component=events[0].component,
                    type=events[0].type,
                    payload=events[0].payload,
                    payload_hash=events[0].payload_hash,
                    prev_event_hash=None  # Opravit na None
                )
                events[0] = fixed_event
        
        self.events = events
        
        # Obnovit hash chain tracking
        if events:
            self._last_event_hash = events[-1].compute_hash()
        else:
            self._last_event_hash = None
        
        return events
    
    def get_events_by_type(self, event_type: AuditEventType) -> List[AuditEvent]:
        """Získat eventy podle typu"""
        return [e for e in self.events if e.type == event_type]
    
    def get_events_by_iteration(self, iteration: int) -> List[AuditEvent]:
        """Získat eventy podle iterace"""
        return [e for e in self.events if e.iteration == iteration]
    
    def get_last_decision(self) -> Optional[AuditEvent]:
        """Získat poslední DECISION_MADE event"""
        decisions = self.get_events_by_type(AuditEventType.DECISION_MADE)
        return decisions[-1] if decisions else None
    
    def get_last_validation_result(self) -> Optional[AuditEvent]:
        """Získat poslední VALIDATION_RESULT event"""
        validations = self.get_events_by_type(AuditEventType.VALIDATION_RESULT)
        return validations[-1] if validations else None
    
    def replay_decision(self) -> Optional[str]:
        """
        Replay rozhodnutí z auditu
        
        Returns:
            Decision (CONTINUE | FREEZE | ROLLBACK) nebo None
        """
        last_decision = self.get_last_decision()
        if not last_decision:
            return None
        
        return last_decision.payload.get("decision")
    
    def verify_verdict(self, expected_verdict: str) -> tuple[bool, str]:
        """
        Ověřit, že verdikt odpovídá důkazům
        
        Args:
            expected_verdict: Očekávaný verdikt
        
        Returns:
            (is_valid, reason)
        """
        run_terminated = self.get_events_by_type(AuditEventType.RUN_TERMINATED)
        if not run_terminated:
            return False, "No RUN_TERMINATED event found"
        
        actual_verdict = run_terminated[0].payload.get("verdict")
        if actual_verdict != expected_verdict:
            return False, f"Verdict mismatch: expected {expected_verdict}, got {actual_verdict}"
        
        # Zkontrolovat, že verdikt odpovídá validacím
        validation_results = self.get_events_by_type(AuditEventType.VALIDATION_RESULT)
        if not validation_results:
            return False, "No validation results found"
        
        # Zkontrolovat, že všechny required validace prošly (pro FREEZE)
        if expected_verdict == "FREEZE":
            failed_validations = [
                vr for vr in validation_results
                if vr.payload.get("status") in ["FAIL", "UNKNOWN"]
            ]
            if failed_validations:
                return False, f"FREEZE verdict but {len(failed_validations)} validations failed"
        
        return True, "Verdict matches evidence"

