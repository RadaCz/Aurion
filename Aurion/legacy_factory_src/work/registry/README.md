# AURION WORK REGISTRY

Contract Registry + Run Ledger pro Aurion.

## Struktura

```
aurion/work/registry/
├── ids.py                  # Deterministické contract_id generování
├── contract_registry.py    # Registry kontraktů
├── run_ledger.py          # Append-only ledger běhů
├── ledger_schema.py       # Schéma ledger entries
├── append_only.py         # Atomic append operace
└── tests/                 # Testy
```

## Contract Registry

Registry ukládá kontrakty deterministicky:
- `work/contracts/<contract_id>.json` - kontrakty
- `work/contracts/index.json` - index kontraktů

### Determinismus

`contract_id` je deterministicky odvozený z obsahu kontraktu:
- Canonical JSON serialization (sorted keys, no whitespace)
- SHA256 hash → prvních 16 hex znaků
- Stejný kontrakt → stejné contract_id
- Změněný kontrakt → jiné contract_id

### Deduplikace

Stejný kontrakt se uloží jen jednou:
- Pokud `contract_id` už existuje, soubor se nepřepíše
- Index se nezdvojí

## Run Ledger

Ledger je append-only účetnictví běhů:
- `work/ledger/run_ledger.jsonl` - JSONL soubor (každý řádek = jeden entry)

### Append-Only

- Žádné přepisování
- Žádné mazání
- Pouze append nových entries
- Atomic append (odolnost proti přerušení)

### Ledger Entry Schema

Každý entry obsahuje:
- `run_id` - ID běhu
- `started_at`, `ended_at`, `duration_ms` - časové údaje
- `mode` - režim (autopilot/manual/factory)
- `contract_id` - ID kontraktu
- `goal_summary` - stručný popis cíle
- `verdict` - FREEZE/ROLLBACK/INCONCLUSIVE/CONTINUE_ALLOWED
- `validation_summary` - počty passed/failed/skipped
- `diff_summary` - souhrn změn
- `proof_path`, `audit_path` - odkazy na proof/audit
- `stop_reason` - důvod zastavení (nullable)
- `schema_version` - verze schématu

## Použití

### Contract Registry

```python
from aurion.work.registry import ContractRegistry
from aurion.core.contract_format import ContractV1

registry = ContractRegistry(work_root=Path("work"))

# Zaregistrovat kontrakt
contract_id = registry.register(contract, source="autopilot")

# Načíst kontrakt
contract = registry.get(contract_id)

# Seznam kontraktů
contracts = registry.list_contracts()
```

### Run Ledger

```python
from aurion.work.registry import RunLedger, LedgerEntry

ledger = RunLedger(work_root=Path("work"))

# Vytvořit entry
entry = LedgerEntry(
    run_id="run_001",
    started_at="2024-01-01T00:00:00Z",
    ended_at="2024-01-01T00:01:00Z",
    duration_ms=60000,
    mode="autopilot",
    contract_id="contract_001",
    goal_summary="Test goal",
    verdict="FREEZE",
    validation_summary={"passed": 1, "failed": 0, "skipped": 0},
    diff_summary={"files_changed": 0}
)

# Append do ledgeru
ledger.append(entry)

# Načíst všechny entries
entries = ledger.read_all()

# Validovat ledger
is_valid, errors = ledger.validate_ledger(registry_root=Path("work"))
```

## Integrace

### Autopilot

Autopilot automaticky:
1. Registruje kontrakty při vytváření
2. Zapisuje ledger entries po verdiktu Core

### Factory/Runner

Factory/runner musí:
1. Vytvořit `run_id`
2. Inicializovat `RunLedger`
3. Zapsat entry po konci běhu

## Testování

```bash
pytest aurion/work/registry/tests/
```

Testy garantují:
- Determinismus contract_id
- Registry write + index
- Deduplikace
- Append-only ledger
- Odolnost proti přerušení
- Integrace s Autopilot

