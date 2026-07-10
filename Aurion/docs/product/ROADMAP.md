# Aurion — Product Roadmap (execution order)

> **North star:** Deterministic core organism → **three products** on one stack: **Strategy game**, **SaaS Studio**, **Portal** (landing / auth / onboarding). DAO + P2E later.  
> **Audit (2026-06):** organism ~68% · original vision ~52% · paid-public-ready ~30–35% — lots of code/tests, less integration, users, ops proof.  
> **Version:** `VERSION.txt` · **Scope:** [CURRENT_SCOPE.md](CURRENT_SCOPE.md) · **Tests:** [TEST_STRATEGY.md](TEST_STRATEGY.md)

Last updated: 2026-06-29 (v706 documentation rebase); sprint log below is historical — current state and P0 focus live in [../STATUS.md](../STATUS.md)

---

## Three products (parallel tracks)

| Product | Goal | Current | Next |
|---------|------|---------|------|
| **Game** | Browser strategy better than Travian + Aurion mechanics | ~52% UX | Golden loop fun, art, human playtest |
| **Studio SaaS** | Order → build → verify → deliver ZIP | ~39% prod | Accounts, billing, monitoring |
| **Portal** | Landing, registration, onboarding, route to Game/Studio | ~15% | Single origin home, auth stub, funnel |

Shared: deterministic core, single origin `:8080`, release gates.

---

## Test suite v2 ✅ (default lane)

- **Default pytest** skips legacy `web_ui` twin, longrun autoplayers, ops meta, browser (flags to re-enable).
- **Daily:** `python -m tools.run_dev_tests_v1` (~3–8 min).
- **Full monolith:** only weekly / pre-release with all `--run-*` flags.
- See [TEST_STRATEGY.md](TEST_STRATEGY.md).

---

| Layer | Role |
|-------|------|
| **Deterministic core** | `aurion_core/`, tick truth, replayable state — frozen; game reads, never mutates ad hoc |
| **Strategy product** | Familiar 4X loop (village → army → map → risk) as **on-ramp**, not identity |
| **Aurion identity** | Season pressure, dungeon/key loop, hero gear, deterministic reports, player flow rail, later governance hooks |
| **Studio SaaS** | Same origin; demo today → production billing later |
| **DAO / P2E** | Deferred; code may exist for gates only |

**Anti-goals:** More pytest without player value · CSS on broken placeholders · extending legacy `web_ui` · doc sediment · 108 root CMD expansion

---

## Phase 0 — Engineering baseline ✅ (maintain)

- [x] Repo hygiene v670, doc map, archive, `.gitignore`
- [x] Modular `aurion_web/play.html` + JS modules
- [x] `play_launcher_v1` (502 fix), release candidate gate
- [x] i18n EN/CS + `label_key` projection + `escHtml`
- [x] `selectedSquad`, map retry states, golden loop browser gate (village→army→map)
- [x] 2467+ pytest; freeze manifest on critical zone

**Maintain:** `pytest -n auto`, `AURION.cmd verify rc`, regen `GOLD_0.md` when `service.py` / core zone changes.

---

## Phase 1 — Playable shell (P0 bugs) ✅ closed

| ID | Deliverable | Done when |
|----|-------------|-----------|
| 1.1 | ASCII-safe shell icons (no mojibake) | Tabs/rails render clean on Windows | ✅ |
| 1.2 | `enrich_status_labels` on all status reads | EN UI never shows Czech fallback from flow | ✅ |
| 1.3 | No raw API codes in UI (`GUIDE_*`, building ids, quest ids) | Map + rails + quest rail use `resolveLabel` / `resolveQuestPreview` | ✅ |
| 1.4 | Travel rejections surfaced with i18n + retry | No silent "server rejected" dead ends | ✅ |
| 1.5 | Browser gate: locale EN↔CS + no console errors | CI green | ✅ |

---

## Phase 2 — Golden 15-minute loop contract ✅ / human feel partial

> **Contract gates** pass many parts of the loop. Screenshots from v706 show **Travian Core Feel** still needs human polish. Do not treat Phase 2 as human-fun complete. See [GOLDEN_LOOP_CONTRACT.md](GOLDEN_LOOP_CONTRACT.md) and [TRAVIAN_CORE_FEEL_GATE.md](TRAVIAN_CORE_FEEL_GATE.md).

**Loop:** found village → build barracks → train squad → pick map target → scout → intel → raid → loot → obvious next step.

| ID | Deliverable | Done when | Status |
|----|-------------|-----------|--------|
| 2.1 | Playwright click-through build→train→scout→raid | One test, live stack, screenshots | ✅ |
| 2.2 | Coach/attention always one primary CTA from `player_flow` | No competing yellow buttons | ✅ |
| 2.3 | Map is hero scene: marches, ETA, risk on tile | No inspector required for decisions | ✅ |
| 2.4 | Army = expedition builder (squad → map) | `selectedSquad` persists tab switch | ✅ |
| 2.5 | Quest rail localized via `title_key` (all t2_* + open_beta) | EN/CS quest chrome consistent | ✅ |
| 2.6 | Human playtest v669 executed + issues filed | `reports/playtests/` updated | 🔄 partial — [HUMAN_PLAYTEST_2026-06-28.md](../../reports/playtests/HUMAN_PLAYTEST_2026-06-28.md) |

---

## Phase 3 — Visual identity (not Travian skin) 🔄 player-visible in progress

> **Legend:** ✅ contract = static grep/gate PASS · 👁 = player-visible quality PASS

| ID | Deliverable | Contract | Player-visible | Status |
|----|-------------|----------|----------------|--------|
| 3.1 | Art direction doc | ✅ | ✅ | [ART_DIRECTION.md](ART_DIRECTION.md) |
| 3.2 | 6 core buildings L0→L3 readable | ✅ | 🔄 v701 SVG upgrade | hq…workshop |
| 3.3 | Village scene: bigger playfield | ✅ | ✅ v700 play-scene.css | ≥70% viewport |
| 3.4 | Map tiles distinct | ✅ | 🔄 | you/enemy/fog/march |
| 3.5 | Production fields | ✅ | ✅ v700 ring | lumberyard…crop_field |
| 3.6–3.11 | IMPLEMENTATION_TODO v3–v8 | ✅ | 🔄 | grep gates pass; art not final |

---

## Phase 3.15 — Travian Core Feel P0 (current priority)

> See [TRAVIAN_CORE_FEEL_GATE.md](TRAVIAN_CORE_FEEL_GATE.md) for PASS criteria.

| ID | Work | Status |
|----|------|--------|
| TCF1 | Victory overlay truth | ✅ v706.1 |
| TCF2 | One primary CTA | ✅ v706.1 |
| TCF3 | CSS authority cleanup | ✅ v706.1 |
| TCF4 | Field/Village switch compact | ✅ v706.1 |
| TCF5 | Reports copy player-facing | ✅ v706.1 |
| TCF6 | Map loading skeleton + tile meaning | ✅ v706.1 |
| TCF7 | Army progressive unlock | ✅ v706.1 |
| TCF8 | Human 5–10 min playtest sign-off | 🔄 open |

---

## Phase 4 — Aurion mechanics (differentiators) 🔄 in progress

Mechanics already in core/API; expose clearly in UI:

| Mechanic | UI surface | Status |
|----------|------------|--------|
| Season / pressure | Season strip + map danger gradient | 🔄 4.1 ✅ compact strip in shell |
| Dungeon + keys | Map POI + inventory hint | 🔄 4.2 ✅ POI hint + `map-dungeon-key-hint` when keys in status |
| Hero gear / salvage / craft | Army tab hero section | ✅ 4.4 |
| Deterministic reports | Reports tab + battle recap juice | 🔄 4.5 ✅ empty CTA + `reports-battle-recap` one-liner |
| Player flow rail | Single next action (not 25 quests visible) | ✅ |

| ID | Deliverable | Done when | Status |
|----|-------------|-----------|--------|
| 4.1 | Season/pressure in active shell (`useLegacyStrips=false`) | Compact season strip in attention rail + map side; i18n `season.*` | ✅ |
| 4.2 | Dungeon hint on map tile when POI present | One line in sidePanel; `label_key` if API provides | ✅ |
| 4.3 | Golden loop: map tile click → side panel | Browser gate clicks recommended/fog-adjacent tile; asserts panel not empty | ✅ |
| 4.4 | Hero gear section in Army tab | salvage/craft hints from status; i18n; escHtml; `army-hero-gear` | ✅ |
| 4.5 | Reports tab empty state golden-loop CTA | player_flow primary or map/scout fallback; `reports-new-badge` on new feed | ✅ |
| 4.6 | Quest rail `next_preview` + claimable localized | `next_preview_key` / `title_key` via `ui_labels` + `resolveQuestPreview` | ✅ |
| 4.7 | Retention/social strips i18n + playtest testids | `attention.js` daily keys; HP1 testids in play.html | ✅ |
| 4.8 | Post-raid loot toast (sessionStorage dedupe) | `detectCombatLootToast` on new feed combat | ✅ |
| 4.9 | Alliance badge in HUD + research chip queue label | `alliance-badge`; `village-research-chip` via `resolveLabel` | ✅ |
| 4.10 | IMPLEMENTATION_TODO v4: gear roles, research tree panel, craft/mafia/hero UI | `gear_by_role`, `village-research-panel`, `craft-salvage-panel`, `mafia-branch-section` | ✅ |
| 4.11 | IMPLEMENTATION_TODO v5: research graph, mafia launch, map biomes, hero spell progress | `research-tree-graph`, `launchMafiaOp`, `biome-var-*`, `hero-spell-progress` | ✅ |
| 4.12 | IMPLEMENTATION_TODO v6: Travian-tier presentation | `isoRing`, `research-tree-rows`, `enemy-shield`, `res-compact`, `rail-slim` | ✅ |
| 4.13 | IMPLEMENTATION_TODO v7: Travian 4-view parity | `village-view-toggle`, `village-fields-ring`, `mapgrid-iso`, `hero-portrait-hud`, `expedition-panel` | ✅ |
| 4.14 | IMPLEMENTATION_TODO v8: world-class game feel | `field-art`, `landscape-backdrop`, `village-gate-enter`, `interior-platform`, `res-ornate`, `tabs-stone` | ✅ |

---

## Phase 5 — Studio SaaS (parallel track)

| ID | Deliverable | Status |
|----|-------------|--------|
| 5.1 | Studio scope doc (demo vs production) | ✅ [STUDIO_SCOPE.md](STUDIO_SCOPE.md) |
| 5.2 | Order → delivery flow without game regressions | Portal `portal-studio-templates` CTA → `/studio/` | ✅ |
| 5.3 | Shared auth/session story with game (same origin) | |

---

## Phase 6 — DAO-driven development (deferred)

- Governance surfaces exist in code; **no player promise** until Phase 2–4 green + human playtest
- See `CURRENT_SCOPE.md` deferred table

---

## Phase 7 — P2E (deferred)

- Wallet/on-chain gates only; not roadmap-active

---

## Phase 8 — Portal (landing / auth / onboarding) 🔄 in progress

| ID | Deliverable | Status |
|----|-------------|--------|
| 8.1 | `/` landing: Game vs Studio vs Docs (not raw play.html) | ✅ |
| 8.2 | Guest + account registration stub (email or OAuth later) | ✅ |
| 8.3 | Onboarding funnel: pick product → tutorial session | ✅ guest ?onboard=1 golden loop |
| 8.4 | Shared session cookie game ↔ studio | ✅ partial (localStorage guest stub) |
| 8.5 | Guest cookie stub (`aurion_guest`) + localStorage fallback | ✅ minimal same-origin |
| 8.6 | Portal funnel: prominent onboard CTA on `/` | ✅ `portal-onboard-primary` → `/onboard.html` |

---

## What Aurion is (not Travian clone)

| Layer | Role |
|-------|------|
| **Deterministic core** | `aurion_core/`, tick truth, replayable state — frozen |
| **Strategy product** | Familiar 4X loop as on-ramp; identity = season, dungeons, hero loop, reports |
| **Studio SaaS** | Order → build → verify → deliver |
| **Portal** | Landing, auth, onboarding into Game or Studio |
| **DAO / P2E** | Deferred |

---

1. **Fix P0 player bugs before new systems**
2. **Every API string → `label_key` + fallback; every dynamic HTML → `escHtml`**
3. **Browser test beats string test** for UI regressions
4. **Touch `service.py` → run `python scripts/freeze_manifest.py --write`**
5. **Do not extend** `clients/game_api/web_ui` or root CMD count
6. **Ship vertical slices** (one loop step end-to-end) not horizontal polish everywhere
7. **Do NOT run full `pytest -n auto` after every change** — see test tiers below (~15–22 min; kills iteration)

---

## Test tiers (mandatory for agents)

| When | Command | ~Time | Purpose |
|------|---------|-------|---------|
| **Daily dev** | `python -m tools.run_dev_tests_v1` | 3–8 min | Product + core gates |
| **Default pytest** | `python -m pytest -q` | ~5–12 min | Skips legacy/longrun/ops/browser |
| **Full monolith** | `pytest -n auto -q --run-legacy --run-longrun --run-ops --run-ui` | ~20 min | Weekly only |
| **After failure** | `pytest --last-failed -q` | varies | Never re-run 2471 tests blindly |

**Agent rule:** default verify = **tier 1 or 2**. Full suite is **opt-in**, not automatic follow-up.

---

## Current sprint (auto-updated)

**Sprint goal:** Kingdom hub v691 ✅ · intuitive meta surfacing · Playwright open-beta gate green.

**v691 deliverables (Kingdom hub UX):**
- Kingdom dock tab + hub modal (alliance, season, dungeon, rally, quests, market, social)
- Next-action chip: dungeon / claim / alliance-join priority
- Dungeon key HUD always visible; social rank HUD pill
- Onboarding step 5 → Kingdom tab spotlight
- Gate: `tests/test_kingdom_hub_v691_v1.py` + `v691_kingdom_hub` in open-beta browser gate

**v692 deliverables (Travian-like UX reset):**

- Persistent taskmaster dock (`taskmaster_dock.js`) — current quest + primary CTA without modal-first flow
- Village fields mode: 4 production cards with level, +/tick, upgrade
- Army tab locked until Barracks; alliance/season/social HUD gated early game
- `player_flow_actions_v1.py`: cost, duration_ticks, disabled_reason on actions
- Map stale-while-revalidate + target_deck/claimable badges; scout report `next_action` CTA
- Gate: `tests/test_play_html_travian_like_first_screen_v1.py`, `test_player_flow_actions_v692_v1.py`, `v692_*` browser gate steps

**v693–v698 deliverables (Travian Core Feel):**

- **v693** — `build_queue_dock.js`, center building cards (market/rally), construction overlay, archer progressive unlock, dock nav gate; gate: `test_play_html_travian_core_screen_v1.py`, `v693_build_queue_dock` browser step
- **v694** — Action metadata: `effect`, `next_hint` on player_flow actions; gate: `test_player_flow_actions_v694_v1.py`
- **v695** — Report CTAs: `next_action` on BUILD/TRAIN/RAID/QUEST feed items; gate: `test_player_feed_next_action_v695_v1.py`
- **v696** — Map strategy grid: tile footer with risk/loot/travel/recommended action; gate: `test_map_strategy_grid_v696_v1.py`
- **v697** — Market tutorial loop: NPC offer seeded at `beta/start` (GET routes read-only); gate: `test_market_tutorial_loop_v697_v1.py`
- **v698** — Village visual growth CSS + tutorial questline CS/i18n gates; gate: `test_village_visual_growth_v698_v1.py`
- Integrator (v698 dev): wiring smoke only — superseded by v699

**v699 deliverables (Stabilization — truth + noise reduction):**

- **P0** — `unit_economy.py` SSOT; `action_preview_v1.py` via `production_engine`; parity tests
- **P1** — Single primary CTA (taskmaster authority); market GET read-only; report `label_key` i18n
- **P2** — `TRAVIAN_CORE_WIRING_PASS` via `test_travian_core_wiring_v699_v1.py`; browser `v699_single_primary_cta` step
- RC green requires full `pytest_canonical.py` + browser gate + `release_candidate_gate_v1.py`
- **v699.1 verify tiers:** `AURION verify rc` (local pre-release) · `AURION verify release` (strict + `--base`) · `AURION verify full` (batched canonical)

**v690 deliverables (Open Beta 1.0 Final):**
- Dungeon navigator hub modal (nearest POIs, keys, recent runs)
- Alliance wars lite in alliance hub (declare / accept / surrender)
- Season hub on `/season/status` + `/season/objectives`
- Social rail + dungeon suggestion rail on map inspector
- Spawn register skips when onboarding active
- Hero paper-doll 6-slot equipment grid
- Gate: `tests/test_open_beta_final_v690_v1.py`

**v680 deliverables (foundations):**
- Army/Rally dock tab + fullscreen army scene + rally hub panel
- Post-raid replay auto-open (`detectCombatVictoryReplay`)
- Market create/accept + tile claim CTA + worker alloc corner
- Alliance hub + season hub HUD pills + expedition week-1 arc banner
- SFX disabled (visual juice only); locale switch restored in HUD
- Gate: `tests/test_roadmap_open_beta_v1.py`

**Next actions (v704+):**
1. Public deploy when owner sets `AURION_PUBLIC_BASE` → `AURION verify release`
2. Studio shared auth (Phase 5.3) — after game VS1 ship
3. Portal funnel polish — parallel, light touch
4. DAO / P2E — explicitly deferred post closed alpha

**v704 deliverables (doklepat roadmap):**
- v700 scene authority: field ring default, play-scene.css, no card-only path
- v701 art: upgraded building SVG silhouettes (`tools/upgrade_village_art_v701.py`)
- v702 VS1: enable_vs1 at beta/start, spawn in onboard, kingdom hub hidden in VS
- v703 combat: auto replay + loot salvage/craft CTAs
- v704 parity: sieges fix, villagers enabled, canonical browser gates, play_client_src sync
- Gate: `tests/test_village_scene_authority_v700_v1.py`

**Verify (daily):**
```powershell
python -m tools.run_dev_tests_v1
python -m tools.release_candidate_gate_v1   # pre-merge
```
