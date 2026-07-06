"""
AURION CONTRACT FORMAT 1.0

Kontrakt je právně-technická smlouva mezi plánem a realitou.

Bez kontraktu Aurion nesmí běžet.

POSVÁTNÉ:
- kontrakt povinný
- invariants povinné (aspoň 1 CRITICAL)
- validation set povinný (aspoň 1 required runtime důkaz)
- required validace musí být PASS
- flaky/unknown/timeout u required = FAIL → rollback
"""
import json
import logging
from dataclasses import dataclass, asdict, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)


class InvariantSeverity(Enum):
    """Závažnost invariantu"""
    CRITICAL = "CRITICAL"  # CRITICAL invariant FAIL = ROLLBACK vždy
    MAJOR = "MAJOR"
    MINOR = "MINOR"


class RiskLevel(Enum):
    """Úroveň rizika"""
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class FlakyPolicy(Enum):
    """Politika pro flaky testy (posvátné pravidlo)"""
    FAIL_ON_FLAKE = "FAIL_ON_FLAKE"  # Default
    RETRY_ON_FLAKE = "RETRY_ON_FLAKE"
    IGNORE_FLAKE = "IGNORE_FLAKE"  # NEDOPORUČUJE SE


class ValidationType(Enum):
    """Typ validace"""
    UNIT = "unit"
    INTEGRATION = "integration"
    E2E = "e2e"
    STATIC = "static"
    RUNTIME = "runtime"
    HEALTH = "health"


@dataclass
class ContractLimits:
    """Limity kontraktu"""
    max_iterations: int = 10
    global_timeout_seconds: Optional[int] = None  # Celkový timeout v sekundách
    budget: Optional[float] = None  # Budget limit
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ContractLimits':
        return cls(**data)


@dataclass
class ContractHeader:
    """
    ContractHeader - MUST HAVE
    
    contract_id (unikátní)
    version (musí být "1.0")
    goal (jedna věta: co má být dosaženo)
    scope (co smí být měněno)
    forbidden (co se nesmí dotknout)
    limits (max_iter, timeout, budget apod.)
    owner (kdo to zadal: člověk / systém)
    """
    contract_id: str
    version: str = "1.0"  # Musí být "1.0"
    goal: str = ""  # Jedna věta: co má být dosaženo
    scope: List[str] = field(default_factory=list)  # Co smí být měněno (povinné)
    forbidden: List[str] = field(default_factory=list)  # Co se nesmí dotknout
    limits: ContractLimits = field(default_factory=ContractLimits)
    owner: str = "system"  # Kdo to zadal: člověk / systém
    created_at: str = field(default_factory=lambda: datetime.now().isoformat() + "Z")
    no_op_policy: str = "strict"  # "strict" or "allow_if_validations_pass" - backward compatible
    
    def to_dict(self) -> Dict[str, Any]:
        result = asdict(self)
        result['limits'] = self.limits.to_dict()
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ContractHeader':
        limits_data = data.pop('limits', {})
        limits = ContractLimits.from_dict(limits_data) if limits_data else ContractLimits()
        data['limits'] = limits
        if 'created_at' not in data:
            data['created_at'] = datetime.now().isoformat() + "Z"
        return cls(**data)


@dataclass
class Invariant:
    """
    Invariant - NESMÍ SE PORUŠIT
    
    Každý invariant musí mít:
    - id
    - description
    - severity (CRITICAL / MAJOR / MINOR)
    - evidence (jak se to dokazuje)
    
    CRITICAL invariant FAIL = ROLLBACK vždy.
    """
    id: str
    description: str
    severity: InvariantSeverity
    evidence: str  # Jak se to dokazuje (validation_id nebo evidence type)
    
    def to_dict(self) -> Dict[str, Any]:
        result = asdict(self)
        result['severity'] = self.severity.value
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Invariant':
        severity_str = data.get('severity', 'CRITICAL')
        if isinstance(severity_str, str):
            data['severity'] = InvariantSeverity(severity_str)
        return cls(**data)


@dataclass
class SuccessCriterion:
    """
    SuccessCriterion - co musí platit
    
    Každé kriterium:
    - id
    - description
    - verification (jak to prokážeš)
    - required (bool)
    
    Pokud required=true a není splněno → nelze FREEZE.
    """
    id: str
    description: str
    verification: str  # Jak to prokážeš (validation_id nebo verification type)
    required: bool = True  # Default: required
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SuccessCriterion':
        data.setdefault('required', True)
        return cls(**data)


@dataclass
class Validation:
    """
    Validation - povinné důkazy
    
    Každá validace:
    - id
    - type (např. unit/integration/e2e/static/runtime/health)
    - command (co se spouští)
    - timeout
    - required (bool)
    - flaky_policy (posvátné pravidlo: default = FAIL_ON_FLAKE)
    
    Chybějící required validace = ROLLBACK.
    Timeout required validace = ROLLBACK.
    """
    id: str
    type: ValidationType
    command: str  # Co se spouští
    timeout_seconds: Optional[int] = None  # Timeout v sekundách
    required: bool = True  # Default: required
    flaky_policy: FlakyPolicy = FlakyPolicy.FAIL_ON_FLAKE  # Default: FAIL_ON_FLAKE
    
    def to_dict(self) -> Dict[str, Any]:
        result = asdict(self)
        result['type'] = self.type.value
        result['flaky_policy'] = self.flaky_policy.value
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Validation':
        type_str = data.get('type', 'unit')
        if isinstance(type_str, str):
            data['type'] = ValidationType(type_str)
        
        flaky_policy_str = data.get('flaky_policy', 'FAIL_ON_FLAKE')
        if isinstance(flaky_policy_str, str):
            data['flaky_policy'] = FlakyPolicy(flaky_policy_str)
        else:
            data['flaky_policy'] = FlakyPolicy.FAIL_ON_FLAKE  # Default
        
        data.setdefault('required', True)
        return cls(**data)


@dataclass
class RiskProfile:
    """
    RiskProfile - doporučené (nice-to-have)
    
    risk_level (LOW/MEDIUM/HIGH)
    požadované minimum validací podle rizika
    """
    risk_level: RiskLevel
    min_validations: Optional[int] = None  # Požadované minimum validací
    
    def to_dict(self) -> Dict[str, Any]:
        result = asdict(self)
        result['risk_level'] = self.risk_level.value
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'RiskProfile':
        risk_level_str = data.get('risk_level', 'MEDIUM')
        if isinstance(risk_level_str, str):
            data['risk_level'] = RiskLevel(risk_level_str)
        return cls(**data)


@dataclass
class ContractV1:
    """
    AURION CONTRACT FORMAT 1.0
    
    Kontrakt je právně-technická smlouva mezi plánem a realitou.
    Bez kontraktu Aurion nesmí běžet.
    """
    header: ContractHeader
    invariants: List[Invariant] = field(default_factory=list)
    success_criteria: List[SuccessCriterion] = field(default_factory=list)
    validation_set: List[Validation] = field(default_factory=list)
    risk_profile: Optional[RiskProfile] = None  # Nice-to-have
    
    def to_dict(self) -> Dict[str, Any]:
        result = {
            "header": self.header.to_dict(),
            "invariants": [inv.to_dict() for inv in self.invariants],
            "success_criteria": [sc.to_dict() for sc in self.success_criteria],
            "validation_set": [val.to_dict() for val in self.validation_set]
        }
        if self.risk_profile:
            result["risk_profile"] = self.risk_profile.to_dict()
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ContractV1':
        header = ContractHeader.from_dict(data["header"])
        invariants = [Invariant.from_dict(inv) for inv in data.get("invariants", [])]
        success_criteria = [SuccessCriterion.from_dict(sc) for sc in data.get("success_criteria", [])]
        validation_set = [Validation.from_dict(val) for val in data.get("validation_set", [])]
        risk_profile = None
        if "risk_profile" in data:
            risk_profile = RiskProfile.from_dict(data["risk_profile"])
        
        return cls(
            header=header,
            invariants=invariants,
            success_criteria=success_criteria,
            validation_set=validation_set,
            risk_profile=risk_profile
        )
    
    def validate(self) -> tuple[bool, List[str]]:
        """
        Validovat kontrakt podle POSVÁTNÉ pravidla
        
        Returns:
            (is_valid, list_of_errors)
        """
        errors: List[str] = []
        
        # 1. Kontrakt povinný (už je vytvořen, takže OK)
        
        # 2. Version musí být "1.0"
        if self.header.version != "1.0":
            errors.append(f"Contract version must be '1.0', got '{self.header.version}'")
        
        # 3. Scope povinný (když chybí scope → kontrakt invalidní)
        if not self.header.scope:
            errors.append("Contract must have scope (at least one allowed path)")
        
        # 4. Invariants povinné (aspoň 1 CRITICAL)
        critical_invariants = [inv for inv in self.invariants if inv.severity == InvariantSeverity.CRITICAL]
        if len(critical_invariants) == 0:
            errors.append("Contract must have at least one CRITICAL invariant")
        
        # 5. Validation set povinný (aspoň 1 required runtime důkaz)
        required_validations = [val for val in self.validation_set if val.required]
        if len(required_validations) == 0:
            errors.append("Contract must have at least one required validation")
        
        # 6. Aspoň jedna required validation musí být runtime nebo e2e
        runtime_validations = [
            val for val in required_validations
            if val.type in [ValidationType.RUNTIME, ValidationType.E2E, ValidationType.HEALTH]
        ]
        if len(runtime_validations) == 0:
            errors.append("Contract must have at least one required runtime/e2e/health validation")
        
        # 7. Contract ID musí být unikátní (nelze validovat bez kontextu, ale struktura je OK)
        if not self.header.contract_id:
            errors.append("Contract must have contract_id")
        
        # 8. Goal musí být specifikován
        if not self.header.goal:
            errors.append("Contract must have goal")
        
        return len(errors) == 0, errors
    
    def get_critical_invariants(self) -> List[Invariant]:
        """Získat všechny CRITICAL invarianty"""
        return [inv for inv in self.invariants if inv.severity == InvariantSeverity.CRITICAL]
    
    def get_required_validations(self) -> List[Validation]:
        """Získat všechny required validace"""
        return [val for val in self.validation_set if val.required]
    
    def get_required_success_criteria(self) -> List[SuccessCriterion]:
        """Získat všechny required success criteria"""
        return [sc for sc in self.success_criteria if sc.required]
    
    def to_legacy_contract(self) -> 'Contract':
        """
        Převést ContractV1 na legacy Contract formát (pro kompatibilitu)
        
        Returns:
            Legacy Contract object
        """
        # Import je relativní - dist je self-contained
        from aurion.core.aurion_core import Contract
        
        # Převést invariants
        legacy_invariants = []
        for inv in self.invariants:
            legacy_invariants.append({
                "id": inv.id,
                "type": "invariant",
                "name": inv.id,
                "critical": inv.severity == InvariantSeverity.CRITICAL,
                "description": inv.description,
                "evidence": inv.evidence
            })
        
        # Převést success criteria
        legacy_success_criteria = []
        for sc in self.success_criteria:
            legacy_success_criteria.append({
                "type": "success_criteria",
                "validation_id": sc.verification,
                "id": sc.id,
                "description": sc.description,
                "required": sc.required
            })
        
        # Převést validation set
        legacy_validation_set = []
        for val in self.validation_set:
            legacy_validation_set.append({
                "id": val.id,
                "type": val.type.value,
                "command": val.command,
                "timeout": val.timeout_seconds,
                "required": val.required,
                "flaky_policy": val.flaky_policy.value
            })
        
        # Extract no_op_policy from header if present (backward compatible)
        no_op_policy = getattr(self.header, 'no_op_policy', 'strict')
        
        return Contract(
            contract_id=self.header.contract_id,
            invariants=legacy_invariants,
            success_criteria=legacy_success_criteria,
            validation_set=legacy_validation_set,
            created_at=self.header.created_at,
            no_op_policy=no_op_policy
        )


def load_contract_from_file(contract_file: Path) -> ContractV1:
    """
    Načíst kontrakt ze souboru (JSON nebo YAML)
    
    Args:
        contract_file: Cesta k souboru s kontraktem
    
    Returns:
        ContractV1
    
    Raises:
        ValueError: Pokud kontrakt není validní
    """
    if not contract_file.exists():
        raise ValueError(f"Contract file not found: {contract_file}")
    
    with open(contract_file, 'r', encoding='utf-8') as f:
        if contract_file.suffix.lower() == '.yaml' or contract_file.suffix.lower() == '.yml':
            import yaml
            data = yaml.safe_load(f)
        else:
            data = json.load(f)
    
    contract = ContractV1.from_dict(data)
    
    # Validovat
    is_valid, errors = contract.validate()
    if not is_valid:
        raise ValueError(f"Invalid contract: {'; '.join(errors)}")
    
    return contract


def create_contract_v1(
    contract_id: str,
    goal: str,
    scope: List[str],
    invariants: List[Dict[str, Any]],
    success_criteria: List[Dict[str, Any]],
    validation_set: List[Dict[str, Any]],
    forbidden: Optional[List[str]] = None,
    limits: Optional[Dict[str, Any]] = None,
    owner: str = "system",
    risk_profile: Optional[Dict[str, Any]] = None,
    no_op_policy: str = "strict"
) -> ContractV1:
    """
    Vytvořit ContractV1 z dat
    
    Args:
        contract_id: Unikátní ID kontraktu
        goal: Jedna věta: co má být dosaženo
        scope: Co smí být měněno (povinné)
        invariants: Seznam invariantů
        success_criteria: Seznam success criteria
        validation_set: Seznam validací
        forbidden: Co se nesmí dotknout (volitelné)
        limits: Limity (volitelné)
        owner: Kdo to zadal (default: "system")
        risk_profile: Risk profile (volitelné)
    
    Returns:
        ContractV1
    
    Raises:
        ValueError: Pokud kontrakt není validní
    """
    # Vytvořit header
    limits_obj = ContractLimits.from_dict(limits or {})
    header = ContractHeader(
        contract_id=contract_id,
        version="1.0",
        goal=goal,
        scope=scope,
        forbidden=forbidden or [],
        limits=limits_obj,
        owner=owner,
        no_op_policy=no_op_policy
    )
    
    # Vytvořit invarianty
    invariant_objs = [Invariant.from_dict(inv) for inv in invariants]
    
    # Vytvořit success criteria
    success_criteria_objs = [SuccessCriterion.from_dict(sc) for sc in success_criteria]
    
    # Vytvořit validation set
    validation_objs = [Validation.from_dict(val) for val in validation_set]
    
    # Vytvořit risk profile (pokud je)
    risk_profile_obj = None
    if risk_profile:
        risk_profile_obj = RiskProfile.from_dict(risk_profile)
    
    contract = ContractV1(
        header=header,
        invariants=invariant_objs,
        success_criteria=success_criteria_objs,
        validation_set=validation_objs,
        risk_profile=risk_profile_obj
    )
    
    # Validovat
    is_valid, errors = contract.validate()
    if not is_valid:
        raise ValueError(f"Invalid contract: {'; '.join(errors)}")
    
    return contract

