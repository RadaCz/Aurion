# MVP 1.0 LOCKDOWN

## Co je MVP 1.0

MVP 1.0 je uzavřený kontrakt pro autonomní produktový vývoj s 100% determinismem a autonomií.

### Komponenty

1. **Determinismus = 100%**
   - Žádné `time.time()`, `datetime.now()`, `random`, `uuid` v truth scope
   - Všechny JSON výstupy jsou canonical (sorted keys, separators)
   - ZIP soubory mají fixed timestamps (1980-01-01)
   - Replay proof: stejný seed state → stejný exporty

2. **Autonomie/Supervisor/Roadmap/Oracle = 100%**
   - Supervisor orchestrates celý stack (Studio, Game, Organism, Roadmap)
   - Budget tracking (delta per cycle, ne total)
   - Oracle timeout/retry/cache s cycle-based backoff
   - Progress fingerprint (deterministic)
   - Stop conditions (ORACLE_TIMEOUT_BUDGET, PRODUCT_STALL, atd.)

3. **Studio MVP = 100%**
   - Order flow: order→demo→full→manifest
   - Deterministic ZIP generation
   - Artifact hashes v manifestu
   - API endpoints: `/orders`, `/deliverables`, `/health`

4. **Game MVP = 100%**
   - Tick + replay proof
   - Product exports: `game/out/tick_snapshot.json`, `tick_events.jsonl`, `economy_snapshot.json`, `season_export.json`, `diagnostics.json`
   - PvE expedition MVP (state_machine_v1.json)
   - PvP raid MVP
   - Market settlement MVP

## Co je OUT OF SCOPE (future modules)

- Advanced PvE content (beyond expedition MVP)
- Advanced PvP features (beyond raid MVP)
- Advanced market features (beyond settlement MVP)
- Multi-player real-time features
- Advanced Studio templates (beyond basic order flow)
- External integrations (beyond Oracle API)

## Gates (Release Criteria)

### Smoke Tests
- `RUN_TESTS_SMOKE.cmd → 0 failed (< 90s)`
- Kritické testy pro autonomii (supervisor/seeder/oracle/determinism gates/criteria evaluators)

### Full Tests
- `RUN_TESTS_FULL.cmd → 0 failed`
- Všechny testy musí projít

### Replay Proof
- Stejný seed state → stejný exporty
- Test: `test_game_replay_proof_v1.py`

### Exports
- `game/out/*` se generuje a je auditované
- `studio/out/*` se generuje a je auditované
- Všechny artefakty mají SHA256 hashes v manifestech

### One-Button Boot
- `START_AURION_SERVER.cmd` spustí celý stack
- Safe budgets preset
- Clean boot (archive workroot, ne delete)

### Progress Evidence
- Po 3 cyklech vzniknou DONE markery pro:
  - 1× studio product item
  - 1× game product item
- Evidence má `hash_before/hash_after`
- `stack_status.json` obsahuje:
  - `stop_reason` (když stopne)
  - `budgets` + `oracle` health + `progress` fingerprint

## Co znamená 100%

- **100% determinismus**: Žádné nondeterminism v truth scope, všechny výstupy jsou canonical
- **100% autonomie**: Supervisor běží bez zásahu, budget tracking, stop conditions
- **100% Studio MVP**: Order flow je uzavřený, všechny artefakty jsou auditované
- **100% Game MVP**: 4 MVP smyčky (Tick+replay, PvE expedition, PvP raid, Market settlement) jsou uzavřené s testy

## Zakázané věci (BLOCKER)

- ❌ Žádné `except:` ani `except Exception:` (pouze specific exceptions)
- ❌ Žádné `time.sleep/time.time/datetime.now/random/uuid` v truth scope
- ❌ Žádná silent modifikace truth artefaktů
- ❌ Žádné přepisování testů jen aby prošly (každá změna testu musí odpovídat změně kontraktu)
- ❌ Žádný zásah do `aurion_core/`

## Roadmap Items

### Studio MVP (5 items)
- `studio-0021`: Order creation → `studio/out/orders/<id>.json`
- `studio-0022`: Demo ZIP → `studio/out/demo/<id>.zip`
- `studio-0023`: Full ZIP → `studio/out/full/<id>.zip`
- `studio-0024`: Deliverable manifest → `studio/out/manifest/<id>.json`
- `studio-0025`: HTTP API endpoints (`/orders`, `/deliverables`, `/health`)

### Game MVP (4 items)
- `game-0021`: Tick + replay proof
- `game-0022`: PvE expedition MVP (`game/out/pve_last_run.json`)
- `game-0023`: PvP raid MVP (`game/out/pvp_last_raid.json`)
- `game-0024`: Market settlement MVP (`game/out/market_snapshot.json`)

Každý roadmap item musí mít:
- `artifact_written:<path>` v `success_criteria`
- `REAL PROGRESS` invariant (hash_before ≠ hash_after nebo new file)
- Evidence v DONE markeru

## Nightly Safe Run

`RUN_NIGHTLY_SAFE.cmd` volá `server_boot.py` s:
- Safe budgets preset
- `--cycles 20`
- Zapíše report do `work_root/.aurion/logs/nightly_report.json`

Dry-run plan test: nevolá síť, pouze ověří strukturu.
