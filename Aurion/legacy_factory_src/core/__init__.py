"""
AURION CORE 1.0 - Clean Import Surface

Exportuje pouze canonical komponenty.
"""
from aurion.core.aurion_core import (
    AurionCore,
    Verdict,
    CoreState,
    CoreStateMachine,
    Contract,
    ValidationResult,
    CoreDecision,
    RunHistory
)

from aurion.core.contract_format import (
    ContractV1,
    ContractHeader,
    Invariant,
    SuccessCriterion,
    Validation,
    create_contract_v1,
    load_contract_from_file
)

from aurion.core.audit_format import (
    AuditLogV1,
    AuditEvent,
    AuditComponent,
    AuditEventType
)

from aurion.core.reference_implementation import (
    run_aurion_core,
    CanonicalDecisionEngine,
    RunLimits,
    RunResult
)

from aurion.core.enforcement import (
    FreezeProvider,
    RollbackProvider,
    DefaultFreezeProvider,
    DefaultRollbackProvider
)

__all__ = [
    # Core
    "AurionCore",
    "Verdict",
    "CoreState",
    "CoreStateMachine",
    "Contract",
    "ValidationResult",
    "CoreDecision",
    "RunHistory",
    # Contract Format
    "ContractV1",
    "ContractHeader",
    "Invariant",
    "SuccessCriterion",
    "Validation",
    "create_contract_v1",
    "load_contract_from_file",
    # Audit Format
    "AuditLogV1",
    "AuditEvent",
    "AuditComponent",
    "AuditEventType",
    # Reference Implementation
    "run_aurion_core",
    "CanonicalDecisionEngine",
    "RunLimits",
    "RunResult",
    # Enforcement Providers
    "FreezeProvider",
    "RollbackProvider",
    "DefaultFreezeProvider",
    "DefaultRollbackProvider",
]

