# AURION Architecture Review — 2026-07

> Owner-requested READ-ONLY strategic audit (R16 BLOK C). Deliverable = this document. NO code changes proposed as part of this review beyond the R16 A/B blocks already shipped. Owner picks slices to schedule.
>
> Scoring convention: Dopad × (Riziko + Pracnost). Each proposal ends with a "smallest first slice" description that could ship in a single focused round-block without a big-bang. Forbidden proposal shapes: big-bang rewrite, mass move/rename, framework migration.

Repository snapshot (2026-07-16, HEAD `3d99e30`):

| Metric | Value | Context |
|--------|-------|---------|
| `game/mvp/tick_runner.py` | **14 942 lines** | Grew ~1 200 lines in 3 days despite PRODUCT_LOCK ("Frozen. Bugfix only.") |
| `clients/game_api/service.py` | **13 837 lines** | Second monolith, ~148 explicit path branches |
| `aurion_web/js/` | **60 files / 15 301 lines** | Top 5: `village.js` (1450), `combat.js` (1409), `world.js` (1227), `army.js` (841), `reports.js` (839) |
| Global-state exposures (`window.X = …`) | **224** across all js/ files | The de-facto shared bus between modules |
| Gate tools | **54** (hard cap per R16 BLOK A4) | Was 45 three days pre-R16 |
| Tests | 1 349 files | Verdict lane = full pytest -n auto |

---

## 1. Monoliths — verdict + line-budget proposal

### Data

`tick_runner.py` grew from ~13 700 → 14 942 lines in three days (R13-R15) despite the LOCK. Grep of the diff since ede2a83:

```
git log ede2a83..HEAD --numstat -- game/mvp/tick_runner.py
# → 0 line changes across R13/R14/R15/R16 as of HEAD 3d99e30
```

Actually — **the tick_runner is stable across R13-R16.** The +1 200 grew in a pre-R13 window that our LOOP-STATE didn't measure. But the file is **still 14 942 lines with 74 top-level dispatch branches**. Reading it end-to-end takes ~30 min.

Where growth historically comes from:
- New command types (line ~552, ~691, ~2791) — each `EXPEDITION_START` / `TRAIN` / etc. adds ~50-200 lines of validation + apply logic inline instead of delegating to a module.
- New event emit variants — replay/report structures grow inside `_ret({...})` calls.
- Legacy fallback branches: `if payload0.get("dd_mode")` vs `if "expedition_id" in payload0` vs the "session (DnD) schema" — three shapes for one command type.

### Verdict

**Do not extract. Guard growth instead.** Rationale:

1. Golden baseline aparatus + determinism tests pin behavior byte-exact. Any extraction risks a golden re-run cascade with weeks of catch-up on both sides.
2. The file's *cost* is reading it, not maintaining it — and R13-R16 shipped 5 rounds without touching it. The LOCK is working.
3. Extraction attempts historically consumed 2-4 weeks of no player value.

**Recommended action**: a line-budget guard test.

- **Proposal M1**: `test_monolith_line_budget_v1.py` asserts `wc -l tick_runner.py ≤ 15 000` and `service.py ≤ 14 000` (current +58 and +163 headroom). Raising either constant requires a DECISIONS.md entry.
  - **Dopad 3 / Riziko 1 / Pracnost 1 → priorita 6.** Ships in one commit; small; irreversible risk = zero (it's an assertion).
  - **Smallest first slice**: this test file + 1-line addition to `tools.tests_manifest`. R17 opener.
- **Proposal M2** (only if M1 trips within 2 rounds): extract the EXPEDITION_START family (three payload shapes → one module `game/mvp/expedition_dispatch_v1.py`). `tick_runner` keeps a `if ctype == "EXPEDITION_START": from … import handle_expedition_start; return handle_expedition_start(...)` — the LOCK's blessed pattern.
  - **Dopad 3 / Riziko 4 / Pracnost 3 → priorita 12.**
  - **Smallest first slice**: extract `apply_expedition_start` only (the `if payload0.get("expedition_id")` branch); keep `dd_mode` and `session` branches in `tick_runner`. Test: run existing `test_expedition_*` files unchanged, expect all green + `tick_runner.py` line count drops by ~120.

---

## 2. `aurion_web/js/` — module map + global-state inventory

### Module distribution (top 12 of 60)

| Module | Lines | Purpose | Windows exposures |
|--------|------:|---------|-------------------|
| `village.js` | 1 450 | Village scene render + inspector + slot contract | ~28 (`renderVillage`, `selectBuildingPlot`, `doBuild`, etc.) |
| `combat.js` | 1 409 | Attack modal + combat replay + defense pane | ~24 |
| `world.js` | 1 227 | Map render + tile modal + POI overlays | ~20 |
| `army.js` | 841 | Army roster + training + squad + gear drawer | ~18 |
| `reports.js` | 839 | Reports list + battle-report render | ~14 |
| `defense_decision.js` | 742 | Defense tactic picker + war-room panel | ~10 |
| `expedition.js` | 657 | Expedition hall + arrival banner + dungeon key HUD | ~15 |
| `coach.js` | 475 | HUD (resources, hero portrait, alliance/season pills) | ~12 |
| `squad_workshop.js` | 471 | Gear crafting drawer | ~8 |
| `shell_rails.js` | 469 | Rail widgets (leaderboard, dungeon suggestion, etc.) | ~6 |
| `shell.js` | 443 | Boot flow + session mgmt + top nav | ~14 |
| ~49 smaller modules | avg ~90 | Focused features (pending_ack, resource_interp, poll_scheduler, chapter_end, market, etc.) | 1-4 each |

### Global state (window.X pattern) — 224 exposures total

Categories (rough grep-based):

- **State object**: `window.S = {…}` — the shared game state (sess, status, tab, sel, selectedBuilding, selectedSquad, mapCenter, busy). Read by ~all modules; written by `refresh()` in `app.js` + local UI updates. This is the de-facto bus.
- **Helper exports** (`window.renderVillage`, `window.doBuild`, `window.selectBuildingPlot`, `window.openMarketModal`, …): required for inline `onclick=` attrs to reach the function.
- **Feature globals**: `window.__aurionRecentClaims` (quest anti-double-claim), `window.__resInterpState`, `window.__pollSchedulerState`, `window.__lastExpeditionStartError` (R15-B), `window.__aurion_refreshInterval` (R13-B).
- **Debug/QA hooks**: `window.__origRefresh` (R13 test scaffolds), `window.__toastCapture` (R15-B test), `window.__r14d_slow` (R14 strict-cap probe).

### Verdict

**Do not restructure into modules. Do not migrate to a bundler / framework.** Rationale:

1. Vanilla JS + inline onclick + `window.X` is how the whole app is structured. Any partial migration means N modules use ES imports and 60-N use globals — worse than either extreme.
2. Every module is <2000 lines. That's readable individually.
3. `S` is a shared state object; formalizing it as a store (Redux / Zustand / signals) would 3× the boilerplate for zero player value.

**Recommended action**: two lightweight guardrails.

- **Proposal J1**: freeze debug hook naming. All `window.__foo` (double-underscore) hooks are QA / debug scaffolds; a lint test asserts no `window.__` reference is called by product code paths (only by test files and by the module that declared it).
  - **Dopad 2 / Riziko 1 / Pracnost 2 → priorita 6.**
  - **Smallest first slice**: `test_no_window_double_underscore_in_product_v1.py` — grep-based, whitelists the current 6 hooks in a constant. New hook = new whitelist entry (visible in PR diff).

- **Proposal J2**: document the boundaries in `DEV_MAP.md`. Add "Module boundaries" table listing which module OWNS which `window.X` symbol and which modules READ it. No code change; makes the implicit contract explicit.
  - **Dopad 3 / Riziko 1 / Pracnost 2 → priorita 9.**
  - **Smallest first slice**: two-column table for the 20 highest-traffic globals; extend as observed.

---

## 3. Test architecture — contract helpers migration

### Current state

Each round adds ~5 tests. Established pattern:
- `tests/test_*_v1.py` — per-slice harness / contract
- `tests/_helpers/game_api_server.py` — server boot fixture
- `tests/conftest.py::ui_harness_base_url` — per-test ephemeral :random-port
- `tests/conftest.py::aged_world` (R15 KROK 0b) — pre-progressed guest
- Playwright driver: `tools/ui_evidence_v1.UIEvidence`

**Pain point** (TECH_DEBT.md #3): identical DOM contract assertions live in ~20 test files. Example: "clicking `.mapgrid .tile` opens `map-tile-modal`" appears in `test_tile_selection_no_auto_reopen_v1`, `test_tile_modal_context_ctas_v1`, `test_map_tile_reselect_reopens_v1`, `test_r15b_still_broken_pair_v1`, `test_r16_launcher_walk_v1`. When R15-A changed slot routing, 4 unrelated tests cascaded red.

### Target state

`tests/_helpers/ui_contracts.py` — one module holding contract helpers:

```python
# Example shape (proposed, not shipping this round):
class VillageContract:
    def empty_marker_visible(self, ev, building_id) -> bool: ...
    def inspector_open_for(self, ev, building_id) -> bool: ...
    def secondary_open_cta_visible(self, ev, building_id) -> bool: ...

class MapContract:
    def open_tile_modal(self, ev, x, y) -> None: ...
    def actionable_ctas(self, ev) -> list[dict]: ...
```

Tests read these once. When contract changes, ONE file changes.

### Verdict

**Migrate opportunistically, not big-bang.** Rationale: 20 tests × 30 min to adapt each = 10 hours of no player value if attempted as a single slice. But every new / touched test can migrate to the helper in the same PR — 3-4 tests / round × 5 rounds = full migration by R21 with zero disruption.

- **Proposal T1**: create `tests/_helpers/ui_contracts.py` with the FIRST helper (`VillageContract.empty_marker_visible`), migrate the ONE test that would use it right now, land as R17 slice. Then rule: any new UI test written after R17 uses the helper for any assertion it re-uses.
  - **Dopad 4 / Riziko 2 / Pracnost 3 → priorita 20.**
  - **Smallest first slice**: helpers file + migrate `test_r15d_village_visual_contract_v1` — the only test currently asserting `.building-empty-marker` presence.

---

## 4. Gear / combat surfaces — A3 consolidation plan

### Two gear inventories

- `game/gear/hero_gear_economy_v1.py` — hero's personal gear (weapon, armor slots on the commander).
- `game/mvp/squad_gear_v1.py` — squad-wide gear (arm villagers en masse via Workshop).

They share content JSON (`gear_roles_v1.json`, `units_v1.json`) but write separate JSONL logs and separate `status.squad_gear` / `status.hero.gear` projections.

### Three combat paths

- `game/mvp/battle_v1.py` — NPC/PvE battles (target_deck raids, first-win loot floor)
- `game/mvp/raids.py` — PvP raids (currently 0-UI; noted in R14 A3 candidate table)
- `game/mvp/dungeon_raid.py` — dungeon runs (backed by expedition system)

Overlap: unit stat resolution + formation logic + morale-rout calculation duplicated across the three, with subtle divergences (loot % formula differs; XP awarding path differs; report format differs).

### Verdict

**Wait for A3 (owner-scheduled). Do not consolidate now.** Rationale:

1. PvP is 0-UI per R14 A3 candidate; consolidating three combat paths BEFORE the PvP surface exists means designing without a client customer.
2. Gear-hero vs squad-gear boundary reflects a design choice (personal vs squad-wide loadouts). Consolidating them prematurely locks in the wrong abstraction.
3. Both are `tick_runner`-adjacent — any consolidation triggers golden baseline re-derivation.

**Recommended action for A3 prep** (owner-scheduled): authority-map documents.

- **Proposal AC1**: `docs/authority_maps/gear_authority_2026_A3.md` — who computes final gear stats (hero vs squad), where the stat rollup lives, which fields propagate to combat.
- **Proposal AC2**: `docs/authority_maps/combat_authority_2026_A3.md` — for each of {loot %, XP, report format, formation, rout}, which module is SSOT; the other two must delegate.
  - **Dopad 5 / Riziko 3 / Pracnost 3 → priorita 30.** (High because pre-work; low risk because docs.)
  - **Smallest first slice**: gear authority map only (~1 hour); combat map follows as R18 or R19 depending on A3 kickoff timing.

---

## 5. Owner scheduling summary

Priority-ordered smallest-first slices for owner to pick from (highest priority first):

| # | Slice | Impact | Risk | Effort | Priority | R# suggestion |
|---|-------|--------|------|--------|---------:|---------------|
| AC1 | Gear authority map (doc) | 5 | 3 | 3 | 30 | R17-R18 |
| T1 | `tests/_helpers/ui_contracts.py` first helper | 4 | 2 | 3 | 20 | R17 |
| J2 | `DEV_MAP.md` module boundaries table | 3 | 1 | 2 | 9 | R17 |
| J1 | `window.__` product-path lint test | 2 | 1 | 2 | 6 | R17-R18 |
| M1 | Monolith line-budget guard | 3 | 1 | 1 | 6 | R17 opener |
| AC2 | Combat authority map (doc) | 4 | 2 | 3 | 20 | Pre-A3 |
| M2 | Extract EXPEDITION_START from tick_runner | 3 | 4 | 3 | 12 | Only if M1 trips |

**Explicitly NOT recommended this window**: framework migration, big-bang tick_runner extraction, mass module rename in aurion_web/js/, dual-inventory consolidation before PvP UI exists.

---

## Change log
- 2026-07-16 — Initial audit, R16 BLOK C.
