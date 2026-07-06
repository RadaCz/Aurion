"""PvE State Machine - Formální definice PvE jako stavového automatu.

PvE smyčka není jen "job + resolve", ale formální stavový automat:
  start → volby → risk → resolve → exit

Tento modul definuje stavy a přechody pro všechny PvE aktivity.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional


class PvEState(str, Enum):
    """Stavy PvE aktivity."""
    IDLE = "IDLE"  # Žádná aktivní PvE aktivita
    STARTED = "STARTED"  # Aktivita zahájena, čeká na volbu
    AWAITING_CHOICE = "AWAITING_CHOICE"  # Čeká na hráčovu volbu (A/B/C)
    RESOLVING = "RESOLVING"  # Probíhá resolve (deterministic outcome)
    COMPLETED = "COMPLETED"  # Úspěšně dokončeno
    FAILED = "FAILED"  # Selhalo (injury, death, retreat)
    ABANDONED = "ABANDONED"  # Hráč opustil aktivitu


class PvEActivityType(str, Enum):
    """Typy PvE aktivit."""
    EXPEDITION = "expedition"  # Expedition (D&D style)
    DUNGEON = "dungeon"  # Dungeon raid
    NPC_ENCOUNTER = "npc_encounter"  # NPC tier battle


class PvEStateMachine:
    """Formální stavový automat pro PvE aktivity."""

    def __init__(self, activity_type: PvEActivityType, activity_id: str):
        self.activity_type = activity_type
        self.activity_id = activity_id
        self.state = PvEState.IDLE
        self.metadata: Dict[str, Any] = {}

    def start(self, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Přechod: IDLE → STARTED → AWAITING_CHOICE"""
        if self.state != PvEState.IDLE:
            return {"ok": False, "error": "invalid_state", "current": self.state.value}
        self.state = PvEState.STARTED
        if metadata:
            self.metadata.update(metadata)
        # Okamžitě přejdi na AWAITING_CHOICE pokud aktivita vyžaduje volbu
        if self.activity_type in (PvEActivityType.EXPEDITION, PvEActivityType.DUNGEON):
            self.state = PvEState.AWAITING_CHOICE
        return {"ok": True, "state": self.state.value, "activity_id": self.activity_id}

    def submit_choice(self, choice: str, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Přechod: AWAITING_CHOICE → RESOLVING"""
        if self.state != PvEState.AWAITING_CHOICE:
            return {"ok": False, "error": "invalid_state", "current": self.state.value}
        if choice not in ("A", "B", "C"):
            return {"ok": False, "error": "invalid_choice", "choice": choice}
        self.state = PvEState.RESOLVING
        self.metadata["choice"] = choice
        if metadata:
            self.metadata.update(metadata)
        return {"ok": True, "state": self.state.value, "choice": choice}

    def resolve(self, outcome: Dict[str, Any]) -> Dict[str, Any]:
        """Přechod: RESOLVING → COMPLETED | FAILED"""
        if self.state != PvEState.RESOLVING:
            return {"ok": False, "error": "invalid_state", "current": self.state.value}
        
        outcome_type = str(outcome.get("outcome") or outcome.get("type") or "SETBACK")
        current_tick = int(outcome.get("resolve_tick") or outcome.get("tick") or 0)
        
        if outcome_type in ("LOOT", "SUCCESS", "EPIC_SUCCESS", "COMPLETED"):
            self.state = PvEState.COMPLETED
            # Set cooldown based on activity type
            if self.activity_type == PvEActivityType.EXPEDITION:
                cooldown_ticks = 10  # Base cooldown for expeditions
            elif self.activity_type == PvEActivityType.DUNGEON:
                cooldown_ticks = 30  # Longer cooldown for dungeons
            else:
                cooldown_ticks = 20
            self.metadata["cooldown_until_tick"] = int(current_tick) + int(cooldown_ticks)
        elif outcome_type in ("SETBACK", "FAIL", "EPIC_FAIL", "FAILED", "INJURY", "DEATH"):
            self.state = PvEState.FAILED
            # Shorter cooldown on failure
            cooldown_ticks = 5
            self.metadata["cooldown_until_tick"] = int(current_tick) + int(cooldown_ticks)
        else:
            # Default to failed for unknown outcomes
            self.state = PvEState.FAILED
            self.metadata["cooldown_until_tick"] = int(current_tick) + 5
        
        self.metadata["outcome"] = outcome
        self.metadata["resolve_tick"] = int(current_tick)
        return {"ok": True, "state": self.state.value, "outcome": outcome}

    def abandon(self) -> Dict[str, Any]:
        """Přechod: libovolný → ABANDONED"""
        if self.state == PvEState.COMPLETED:
            return {"ok": False, "error": "cannot_abandon_completed"}
        self.state = PvEState.ABANDONED
        return {"ok": True, "state": self.state.value}

    def exit(self) -> Dict[str, Any]:
        """Přechod: COMPLETED | FAILED | ABANDONED → IDLE (cleanup)"""
        if self.state not in (PvEState.COMPLETED, PvEState.FAILED, PvEState.ABANDONED):
            return {"ok": False, "error": "cannot_exit_active", "current": self.state.value}
        prev_state = self.state
        self.state = PvEState.IDLE
        return {"ok": True, "previous_state": prev_state.value, "state": self.state.value}

    def tick(self, current_tick: int) -> Dict[str, Any]:
        """Process tick: update cooldowns, progress, timeouts.
        
        Returns:
            {
                "ok": bool,
                "state_changed": bool,
                "cooldown_remaining": Optional[int],
                "progress": Optional[Dict[str, Any]],
            }
        """
        result = {
            "ok": True,
            "state_changed": False,
            "cooldown_remaining": None,
            "progress": None,
        }
        
        # Track cooldown if activity completed/failed
        if self.state in (PvEState.COMPLETED, PvEState.FAILED):
            cooldown_until = self.metadata.get("cooldown_until_tick", 0)
            if cooldown_until > 0:
                remaining = max(0, int(cooldown_until) - int(current_tick))
                result["cooldown_remaining"] = remaining
                if remaining == 0 and self.state == PvEState.COMPLETED:
                    # Cooldown expired, can start new activity
                    result["cooldown_expired"] = True
        
        # Track progress for long-running activities
        start_tick = self.metadata.get("start_tick", 0)
        if start_tick > 0:
            elapsed = int(current_tick) - int(start_tick)
            result["progress"] = {
                "elapsed_ticks": elapsed,
                "start_tick": int(start_tick),
                "current_tick": int(current_tick),
            }
        
        return result

    def to_dict(self) -> Dict[str, Any]:
        """Serializace stavu pro uložení do truth."""
        return {
            "schema": "pve_state_machine_v1",
            "activity_type": self.activity_type.value,
            "activity_id": self.activity_id,
            "state": self.state.value,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> PvEStateMachine:
        """Deserializace z truth."""
        activity_type = PvEActivityType(str(data.get("activity_type", "expedition")))
        activity_id = str(data.get("activity_id", ""))
        sm = cls(activity_type, activity_id)
        state_str = str(data.get("state", "IDLE"))
        try:
            sm.state = PvEState(state_str)
        except ValueError:
            sm.state = PvEState.IDLE
        sm.metadata = dict(data.get("metadata", {}))
        return sm


def validate_pve_state_transition(
    current_state: PvEState,
    target_state: PvEState,
    activity_type: PvEActivityType,
) -> Dict[str, Any]:
    """Validace přechodu stavů podle pravidel PvE automatu."""
    valid_transitions: Dict[PvEState, List[PvEState]] = {
        PvEState.IDLE: [PvEState.STARTED],
        PvEState.STARTED: [PvEState.AWAITING_CHOICE, PvEState.RESOLVING, PvEState.ABANDONED],
        PvEState.AWAITING_CHOICE: [PvEState.RESOLVING, PvEState.ABANDONED],
        PvEState.RESOLVING: [PvEState.COMPLETED, PvEState.FAILED, PvEState.ABANDONED],
        PvEState.COMPLETED: [PvEState.IDLE],
        PvEState.FAILED: [PvEState.IDLE],
        PvEState.ABANDONED: [PvEState.IDLE],
    }
    
    allowed = valid_transitions.get(current_state, [])
    if target_state not in allowed:
        return {
            "ok": False,
            "error": "invalid_transition",
            "from": current_state.value,
            "to": target_state.value,
            "allowed": [s.value for s in allowed],
        }
    return {"ok": True}
