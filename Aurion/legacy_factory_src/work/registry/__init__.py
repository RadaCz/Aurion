"""
AURION WORK REGISTRY — Contract Registry + Run Ledger

Registry ukládá kontrakty deterministicky a udržuje index.
Ledger je append-only účetnictví běhů.
"""
from aurion.work.registry.ids import compute_contract_id
from aurion.work.registry.contract_registry import ContractRegistry
from aurion.work.registry.run_ledger import RunLedger
from aurion.work.registry.ledger_schema import LedgerEntry

__all__ = [
    "compute_contract_id",
    "ContractRegistry",
    "RunLedger",
    "LedgerEntry",
]

