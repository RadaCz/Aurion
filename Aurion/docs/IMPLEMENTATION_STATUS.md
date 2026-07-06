# Implementation Status - Missing Features Completion

Tento dokument popisuje stav implementace chybějících funkcí podle auditu.

## ✅ Dokončeno

### 0️⃣ Autonomie runtime / Ops čitelnost
- ✅ **Ops summary endpoint** (`/api/game/ops/summary`) – stabilní, deterministické (bez času)
- ✅ **Portal Ops panel** (`aurion_web/index.html`) – UI-only render: stop_reason/stop_explain, per-cycle delta, budgets consumption/delta
- ✅ **UI "quiet refresh" režim** (`clients/game_api/web_ui/ui/ui_core_impl.js`) – intervaly respektují `document.hidden` a `UI_STATE.net.inflight_count`, Reports refresh je zpomalený (méně flickeru / méně background churn)
- ✅ **YES / PROGRESS PROOF V1** (`truth/scoreboard.json` + `truth/scoreboard_delta.json`) – deterministické metriky + delta verdict, zákaz NO-OP FREEZE bez prokazatelného zlepšení

### 1️⃣ PvE / Dungeon smyčka
- ✅ **Explicitní drop policy klíčů** (`game/content/faucets/expedition_key_drops_v1.json`, `game/content/faucets/dungeon_key_drops_v1.json`)
  - Definice kde padají klíče (expedition, dungeon_clear, npc_tier)
  - Pravděpodobnosti per source
  - Per-tier cap a diminishing returns
- ✅ **Formální stavový automat** (`game/mvp/pve_state_machine.py`)
  - Stavy: IDLE → STARTED → AWAITING_CHOICE → RESOLVING → COMPLETED/FAILED
  - Validace přechodů
  - Serializace pro truth
- ✅ **World.stats guard** (`game/mvp/guardian_keys.py`)
  - Kontrola: `keys_minted_by_tier >= keys_spent_by_tier`
  - Alert (ne runtime block)
  - Integrace do `tick_runner.py`

### 2️⃣ Research / Identity layer
- ✅ **Rozšířený research strom** (`game/content/research/research_tree_enhanced_v1.json`)
  - Prerequisites (např. path_b → military_doctrine)
  - Konfliktní větve (mutually exclusive)
  - Identity impact definice
- ✅ **Identity impact systém** (`game/mvp/research_identity.py`)
  - Vliv na PvE (loot mult, stat mod, key drop chance)
  - Vliv na market (fee reduction, bulk trade unlock)
  - Vliv na combat (attack/defense bonuses)
  - Vliv na DAO (voting power, proposal creation)
- ✅ **Seasonal reset policy**
  - Definice v research_tree_enhanced_v1.json
  - Preserve identity (branches), reset completed techs

### 3️⃣ Market
- ✅ **Role-based market access** (`game/mvp/market_guards.py`)
  - Role: player, trader, merchant, admin
  - Research identity určuje role (signals → trader)
  - Kontrola přístupu k create_offer, flip_offer, bulk_trade
- ✅ **Anti-hoarding guard**
  - Alert pokud hráč drží > 5% supply AND > 3x průměr
  - Soft cap (alert, ne blok)
  - Tracking v ops/market_hoarding_alerts.jsonl
- ✅ **Price discovery telemetry**
  - Median price by item
  - Volatility index (coefficient of variation)
- ✅ **Explicitní sink definition**
  - Sink accounts z world_config
  - Sink operations (listing fee, accept fee, premium fee)
  - Total sunk tracking z wallet_ledger

## 🚧 Částečně dokončeno / Potřebuje integraci

### 4️⃣ Season dominance / meta-vítězství
- ✅ Základní dominance check existuje v `tick_runner.py` (season end block)
- ✅ Explicitní dominance metrics (`game/mvp/season_dominance.py::compute_dominance_metrics`)
- ✅ End-of-season resolution (`game/mvp/season_dominance.py::apply_end_of_season_resolution`)
- ✅ Season resolution artifact (`workdir/out/season_resolution.json`)
- ✅ Stagnation guard alert (`game/mvp/season_dominance.py::check_stagnation` + tick_runner periodic call)

### 5️⃣ DAO / Governance
- ⚠️ Základní DAO existuje (`game/mvp/governance.py`, `game/mvp/dao_schema.py`)
- ⚠️ Proposal lifecycle: submit → vote → accept existuje
- ✅ Deterministická aplikace rozhodnutí (patch jako jediný vstup) (`game/mvp/dao_patch_apply.py`)
- ✅ Guard proti no-op proposals (`game/mvp/governance.py::_is_noop_proposal` + audit bump)
- ⚠️ Audit metriky: částečně (noop_rejected_total existuje), chybí kompletní accepted/rejected/rollback set

### 6️⃣ Guardian layer
- ✅ Keys invariant guard (`game/mvp/guardian_keys.py`)
- ✅ Unified invariant runner (`tools/invariant_runner.py`)
- ✅ Fail modes (warn/freeze) + action artifact (`tools/guardian_unified_runner_v1.py`)
- ✅ Snapshot mode: implementováno (tools/guardian_unified_runner_v1.py, freeze snapshot workflow)
- ⚠️ Season report summary: dílčí přes season_resolution.json, chybí agregace do ops summary

### 7️⃣ Truth / Ops separace
- ⚠️ Canonical JSON existuje (`aurion_core/canonical_json.py`)
- ⚠️ Explicitní enforcement (stejný order, float handling): částečně (canonical_dumps + guard testy)
- ✅ Patch replay verification (`game/mvp/truth_verification.py` + `tools/patch_replay_verify.py`)
- ✅ Nondeterminism report (`game/mvp/truth_verification.py` + `tools/determinism_mines_scan`)

## 📝 Poznámky k implementaci

### Integrace do existujícího kódu

1. **PvE State Machine**: Potřebuje integraci do `expedition_engine.py` a `dungeon_raid.py`
2. **Research Identity**: Potřebuje volání v:
   - `expedition_engine.py` (apply_research_identity_to_pve)
   - `item_market.py` (apply_research_identity_to_market)
   - Combat resolution (apply_research_identity_to_combat)
   - `governance.py` (apply_research_identity_to_dao)
3. **Market Guards**: Potřebuje integraci do `item_market.py`:
   - `check_market_role_access` před create_offer
   - `check_anti_hoarding` před accept_offer
   - `compute_price_discovery` v tick runneru
4. **Keys Guard**: ✅ Již integrováno do `tick_runner.py`

### Další kroky

1. **Season Dominance**: Rozšířit `season_v1.py` o dominance metrics a end-of-season resolution
2. **DAO**: Rozšířit `governance.py` o deterministickou aplikaci a guards
3. **Guardian Unified Runner**: Vytvořit `game/mvp/guardian_unified.py`
4. **Truth/Ops**: Vytvořit `game/mvp/truth_verification.py`

## 🎯 Priorita dokončení

1. **Vysoká**: Integrace research identity do gameplay loops
2. **Vysoká**: Season dominance metrics a resolution
3. **Střední**: DAO deterministická aplikace
4. **Střední**: Guardian unified runner
5. **Nízká**: Truth/Ops verification (nice to have, ale architektura je již solidní)
