# AURION WORK PROOF — Forensic Run Artifact Packager

Proof Packager vytváří forenzní balíčky z každého běhu Aurionu.
Každý běh = jeden proof bundle (read-only, immutable, verifiable).

## Principy

### 1. Jeden běh = jeden proof bundle

Každý běh Aurionu vytvoří jeden samostatný důkazní artefakt:
- Jednoznačně identifikuje běh
- Obsahuje vše potřebné k forenzní analýze
- Je read-only
- Lze zabalit, archivovat, přenést
- Lze validovat offline

### 2. Immutability

Po vytvoření proof bundle:
- Soubory jsou read-only (best effort, cross-platform)
- API neumožňuje přepsání, update, delete
- Validator detekuje změny (hash mismatch)

### 3. Hash Chain Integrity

Všechny hashe jsou canonical:
- Canonical JSON (sorted keys, UTF-8, no whitespace)
- SHA256 hashing
- Hash chain: contract_hash, ledger_entry_hash, diff_hash, environment_hash → bundle_hash

## Struktura Proof Bundle

```
aurion/work/proofs/<run_id>/
├── proof.json              # Hlavní manifest
├── contract.json           # Exact copy kontraktu
├── ledger_entry.json       # Kopie z run_ledger.jsonl
├── checksums.json          # Hash všech souborů
├── env.json                # Runtime environment snapshot
├── audit/                  # Audit artefakty (read-only)
└── diff/                   # Diff summary nebo hash
    └── summary.json
```

## proof.json Schema

Povinná pole:
- `proof_version`: "1.0"
- `run_id`: ID běhu
- `contract_id`: ID kontraktu
- `verdict`: FREEZE/ROLLBACK/INCONCLUSIVE/CONTINUE_ALLOWED
- `started_at`, `ended_at`, `duration_ms`: Časové údaje
- `ledger_entry_hash`: Hash ledger_entry.json
- `contract_hash`: Hash contract.json
- `diff_hash`: Hash diff/summary.json (nebo prázdný hash)
- `environment_hash`: Hash env.json
- `bundle_hash`: Hash celého bundle (všechny soubory kromě proof.json a checksums.json)
- `schema_version`: "1.0"

## Použití

### Vytvoření Proof Bundle

```python
from aurion.work.proof import ProofPackager

packager = ProofPackager(work_root=Path("work"))

bundle_dir = packager.create_bundle(
    run_id="run_001",
    contract=contract_dict,
    ledger_entry=ledger_entry_dict,
    audit_paths=[Path("audit/run_001.json")],
    diff_summary={"files_changed": 5, "lines_changed": 100},
    environment={"os": "linux", "python": "3.10"},
    started_at="2024-01-01T00:00:00Z",
    ended_at="2024-01-01T00:01:00Z",
    duration_ms=60000,
    verdict="FREEZE"
)
```

### Validace Proof Bundle

```python
from aurion.work.proof import ProofValidator

validator = ProofValidator(work_root=Path("work"))

is_valid, errors = validator.validate_bundle(
    run_id="run_001",
    registry_root=Path("work")  # Pro kontrolu existence contract_id
)

if not is_valid:
    print(f"Bundle invalid: {errors}")
```

## Hash Chain

1. **contract_hash**: SHA256(contract.json)
2. **ledger_entry_hash**: SHA256(ledger_entry.json)
3. **diff_hash**: SHA256(diff/summary.json) nebo prázdný hash
4. **environment_hash**: SHA256(env.json)
5. **bundle_hash**: SHA256(concat(all file hashes except proof.json and checksums.json))

## Integrace

### Autopilot

Autopilot automaticky vytváří proof bundle po každé iteraci:
- Registruje kontrakt
- Zapisuje ledger entry
- Vytváří proof bundle

### Factory/Runner

Factory/runner musí:
1. Po ukončení běhu zavolat `ProofPackager.create_bundle()`
2. Předat všechny potřebné artefakty
3. ProofPackager nikdy nerozhoduje, pouze balí důkazy

## Testování

```bash
pytest aurion/work/proof/tests/
```

Testy garantují:
- Vytvoření bundle s všemi soubory
- Read-only enforcement
- Vazba na ledger (hash chain)
- Determinismus hashů
- Odolnost vůči chybějícím volitelným částem

## Zákazy

**FORBIDDEN:**
- Ukládání secrets
- Závislost na externích službách
- Mazání starých proof bundles
- Zápis mimo aurion/work/
- Přepisování nebo mazání bundle

## Verifikace

Proof bundle lze validovat offline:
- Ověřit hash chain
- Ověřit vazbu na ledger
- Ověřit vazbu na contract registry
- Ověřit checksums.json

