# DEV_MAP.md - Kde co žije (SSOT Flow)

**Účel:** Rychlá reference pro vývojáře - kde najít SSOT, API, a UI implementaci pro každý feature.

**Kanonický player klient je `aurion_web/play.html` + `aurion_web/js/*.js`.** `clients/game_api/web_ui/` a `clients/telegram_mini_app/` jsou legacy dvojčata (maintenance-only) — staré entry mapované na `telegram_mini_app` UI soubory jsou v git historii tohoto souboru (revize před 2026-07-10); jejich backendová pravda (dungeon_raid, weekly_stats, daily_quests, battle_v1, market) platí dál a je zachycená v tabulkách níže.

_Last reviewed: 2026-07-16._

## Test lanes (R16 BLOK A3)

Run tests through the appropriate lane. All lanes exclude `quarantine`-marked tests (R16 rule: assertions never soften; flaky = quarantine + issue, not weakened assertion).

| Lane | Command | Scope | Duration budget | When to run |
|------|---------|-------|-----------------|-------------|
| `dev` | `py -m tools.run_test_lane_v1 dev [-n auto]` | Fast tests only (excludes `ui_harness`, `longrun`, `slow_io`, `quarantine`) | < 5 min | Every commit; while iterating |
| `ui-harness` | `py -m tools.run_test_lane_v1 ui-harness [-n auto]` | Chromium/Playwright only (`-m ui_harness and not quarantine`) | 5–15 min | Nightly / after UI-touching commits |
| `full` | `py -m tools.run_test_lane_v1 full [-n auto]` | Everything except `quarantine` | ≤ 15 min target (R16 goal) | Pre-release; end of round |
| `quarantine` | `py -m tools.run_test_lane_v1 quarantine` | ONLY quarantined tests (diagnostic) | varies | When looking at flake-fix work |

Also legacy paths still available:
- `py -m tools.run_dev_tests_v1` — pre-R16 dev lane (kept for owner muscle-memory; will unify with `run_test_lane_v1 dev` when the migration completes).
- `py -m tools.release_candidate_gate_v1` — pre-release journey gate; replaces meta-aggregators long-term (R16 BLOK A4 thinning).

Markers documented in `pytest.ini`; the tiering rules are:
- `ui_harness` marker on any test that boots Chromium via `ui_evidence_v1` or Playwright directly.
- `heavy_io` xdist_group on subprocess-spawning tests (closed_alpha_gate, opus, aged_world, R16 launcher walk) — serializes across xdist workers.
- `quarantine` marker on flaky tests with precise-cause docstring + issue link. NEVER used to hide a real bug.



---

## Core loop surfaces (kanonický klient)

| Feature | Backend truth | API | UI (aurion_web/js) |
|---|---|---|---|
| Village / fields / build | `game/mvp/tick_runner.py` (dispatch) + production snapshot | `/api/game/state`, `/api/game/quick/build` | `village.js`, `build_queue_dock.js` |
| Map / world / filtry | `game/world/map_generator.py`, `map_poi_resolver_v1.py`, `game/mvp/fog_of_war_v1.py` | `/api/game/ui/world`, `/api/game/village_at` | `world.js`, `map_interact.js`, `farm_list.js` |
| Army / training | per-unit gates zrcadlí engine (`game/mvp/unit_economy.py`, `units_v1.json`) | `/api/game/quick/train` | `army.js`, `unit_figurine.js` |
| Combat / battle replay | `game/mvp/battle_v1.py` (NPC), `game/mvp/raids.py` (PvP), `game/mvp/squad_combat_v1.py` | reports + replay payloady | `combat.js`, `travel.js` |
| Raid rewards (loot %, per-win commander XP) | `battle_v1.py` (`loot_percent`/`max_loot_percent` params, hardcoded default 80bp/100bp — no ruleset overrides it); `game/mvp/raid_win_hero_xp_v1.py` (flat +5 hero XP, idempotent by report id, always-on, wired via `npc_loop.apply_npc_reward_if_needed`, `tick_runner._resolve_battle`, `raids.resolve_raid`) | `ATTACK` command → `battle_report_v1`; XP surfaces as `hero_xp_gain` on `combat_outcome_v1` | `army.js` (`heroProgressHintHtml` — no new UI, reads existing `hero.xp`), `reports.js`/`player_feed_v1.py` body line |
| First-win loot floor | `game/mvp/first_win_loot_floor_v1.py` (FIRST_WIN_LOOT_FLOOR=120 per resource, deterministic, always-on, mints resources exactly-once via `player_stats.first_win_bounty` — replay + subsequent-win + NPC-attacker guarded, in-memory mutation to avoid disk-write race with the tick's atomic villages write). Wired from both player-initiated combat paths: `tick_runner._resolve_battle` (BATTLE_RESOLVE) and `raids.resolve_raid` (RAID_RESOLVE). | `battle_report_v1`/`raid_report_v0` gain `first_win_bounty: {topup, floor}`; report `loot` rewritten to floored totals so feed reads honest | `shell.js` (🎁 First raid bounty line under combat card); i18n `reports.firstRaidBounty` (EN+cs) |
| Scout (skutečná jednotka) | `game/mvp/scout_ops_v1.py` (train/consume/risk/return) | `SCOUT_SEND`, `/api/game/quick/scout` | `army.js`, `scout_flavor.js`, `world.js` |
| Threat / defense / retaliation | `game/mvp/threat_retaliation_v1.py` | status projekce (defense pole) | `defense_decision.js`, `shell.js` (warning banner) |
| Reports / player feed | `game/mvp/player_feed_v1.py` (`build_player_feed`), `clients/game_api/last_action_report.py` | `/api/game/reports`, `status.player_feed` | `reports.js` |
| Quests / golden path | `game/mvp/quests_v1.py`, `questline_v1.py`, obsah `game/content/quests/` | `status.daily_quest`, quest payloady | `quests.js`, `taskmaster_dock.js` |
| Active orders (global spine: threats+marches+scouts+expedice; build/train jen mimo Village) | queue projekce ve statusu | `/api/game/state` queues | `active_orders.js` |
| Village command center v713 (welcome-back, priority alerts, build focus, research/workshop chipy, tiery) | feed/queues/travels/squad_gear projekce; `status.troop_upkeep` (`status_cli._troop_upkeep_projection`) | `/api/game/state` | `village.js` (renderVillagePriorityAlerts, renderVillageBuildFocus, villageSinceLastTimeHtml), `coach.js` (res ETA), `active_orders.js` (de-dup) |
| Daily/weekly cíle (HUD) | `game/mvp/daily_quests.py`, `game/mvp/weekly_stats.py` (`WEEKLY_BADGE_THRESHOLDS`) | `/api/game/state` → `daily_quest`, `stats.weekly` | `quests.js`, `taskmaster_dock.js` |
| Onboarding / first session | `game/mvp/player_flow_v1.py` | `/api/game/beta/start` (vs1) | `entry_flow.js`, `first_session.js`, `onboard_*.js`, `coach.js` |

## Depth surfaces

| Feature | Backend truth | API | UI |
|---|---|---|---|
| Building projections ("next upgrade + why") | `game/mvp/building_projection_v1.py` wraps `action_preview_v1.preview_build()` for every projectable building; `status_cli._building_projections()` | `status.village.building_projections` via `/api/game/state` | `village.js` (`projectionHint()`, consumed in `buildingInspectorInnerHtml`) |
| Hero gear (drop→equip→salvage→craft) | `game/gear/hero_gear_state_v1.py`, `hero_gear_combat_v1.py`, `hero_gear_economy_v1.py`, `hero_gear_projection_v1.py`; law: `game/contracts/game_gear_law_contract_v1.json` | `EQUIP_GEAR`/`UNEQUIP_GEAR`, `SALVAGE_ITEM`, `CRAFT_HERO_GEAR_FROM_SHARDS`, `/api/game/inventory` | `gear_panel.js` |
| Hero gear → combat effect (regular ATTACK path) | `game/gear/hero_gear_battle_bridge_v1.py` reads inventory equipped items → composes into `modifiers.player_damage_multiplier` (sentinel-guarded); `tick_runner.py` ATTACK handler calls the bridge before `resolve_battle_v1`. Dungeon path uses the same modifiers hook via `dungeon_raid.py`. | (in-engine wire — no dedicated API) | headline chip via `gear_combat.damage_bonus_pct` in `gear_panel.js`, `combat.js`, `village.js` |
| Visibility-of-depth badges (Round-2 arc) | JS-only helpers over server projections | (in-UI wire — no dedicated API) | `army.js` (`unitRoleBadgeHtml`, `heroClassBadgeHtml`), `expedition.js` (`expeditionTierBadge`, `expeditionPrimaryReward`), `village.js` (`buildingRoleBadgeHtml`), `squad_workshop.js` (`squadWsTierChip`), `reports.js` (`reportVerdictBadgeHtml`), `research.js` (`researchTierBadgeHtml`) — shared `.army-role-badge` / `.village-role-badge` / etc. CSS classes in `play.css` |
| Squad gear (blueprint→craft→arm villagers) | `game/gear/squad_gear_projection_v1.py`; `CRAFT_UNIT_GEAR`/`EQUIP_VILLAGERS` v tick_runner | quick craft routes | `squad_workshop.js` (fáze 2 UI otevřená) |
| Dungeons (klíče, choice breach/hold/gamble, net_gain, pain messages) | `game/mvp/dungeon_raid.py` (kanonický zdroj HERO_GEAR; key check tier≥3), `battle_v1.py` (`pain_messages`, `lost_villager_names` z `game/content/*_v1.json`) | `DUNGEON_RAID`, `/api/game/reports` | `dungeon_hub.js`, `combat.js`, `reports.js` |
| Expedice (D&D textovka) | `game/alpha/expeditions.py` + advance v tick_runner | `EXPEDITION_SEND/START/CHOOSE/CLAIM` | `expedition.js`, `expedition_arc.js` |
| Research | `game/mvp/research_surface_v1.py`, strom `game/content/research_tree_enhanced_v1.json`, lab-gated `RESEARCH_START` | status projekce | `research.js` |
| Market / hero market | `game/mvp/market.py`, `game/mvp/hero_market_mvp_v1.py` | market routes | `market.js` |
| Marches / travel | `TRAVEL_START` (`payload.{to_x,to_y,mode}`) | travel routes | `marches_dock.js`, `travel.js` |
| Klíče (economy) | `inventory.json` items `type:"key"`; drop/consume v `dungeon_raid.py`; trade v `market.py` | `/api/game/inventory` | `gear_panel.js`, `dungeon_hub.js` |

## Cross-cutting

| Concern | Kde |
|---|---|
| i18n (EN SSOT, cs mirror) | `aurion_web/i18n/en.js` + `cs.js`; backend emituje stabilní klíče + params, frontend renderuje |
| Feature gating (VS1) | `world_config.json` `vertical_slice.ui_hide` → API 403 `disabled_by_vertical_slice`; testy: `tests/_helpers/vs1.ensure_vs1_contract_surfaces` |
| Determinismus / goldeny | `game/golden/`, `tools/game_golden_baseline.py`; deterministické gate ×2 byte-identické |
| Loop-level proof | `tools/play_html_golden_loop_gate_v1.py`, browser gaty (Playwright), `reports/game_loop_gate_*.json` |
| UI evidence harness (Round 6) | `tools/ui_evidence_v1.UIEvidence` — Playwright wrapper. Use `with UIEvidence(slice='<tag>') as ev:` in a test, mint guest via `/api/game/beta/start`, seed localStorage, snap before/after PNGs into `reports/ui_review/<tag>/` (gitignored via `reports/**/*.png`). Canonical usage: `tests/test_claim_cta_vanishes_after_click_v1.py`. Smoke gate: `tests/test_ui_evidence_harness_smoke_v1.py`. |

---

## First-Run Entry Flow (identity → faction → doctrine → founding)

**Surface:** Full-screen overlay před prvním založením vesnice (`?onboard=1` i běžný first-run); skip povolen, po dokončení se neopakuje.

**SSOT:** players.json → `nickname` (identity), `faction_id` (faction), `default_defense_tactic` (doctrine); completion flag `localStorage.aurion.entry_done` + existující session.

**API:**
- `POST /api/game/beta/start` — přijímá `desired_name` + `faction_id` (validace proti `game/config/factions_v1.json`, neznámé → REGISTER default)
- `POST /api/game/player/set_default_defense_tactic` — doctrine mapa: shield→FORTIFY_DELAY, spear→PIKE_WALL, wind→SKIRMISH_KITE

**UI Files:**
- `aurion_web/js/entry_flow.js` — celý flow (testidy `entry-*`)
- `aurion_web/js/shell.js` `boot()` — hook před `startFreshSession(opts)`
- `aurion_web/aurion-shell.css` — `.entry-*` styly
- i18n: `entry.*` klíče v `en.js`/`cs.js`

**Tests:** `test_entry_flow_wiring_v1.py`, `test_beta_start_faction_v1.py`

---

## First Conflict Guidance (named threat + honest action reason)

**Surface:** Map mission banner, map tile badge (🏴 jméno), attack modal titulek + preview (risk / expected losses / Wait).

**SSOT:** `target_deck_v1.py` → per-entry `threat_name` (deterministické z id), `action_reason` (unscouted/no_troops/outmatched/ready), `militia_needed` (práh brány def_strength−1); `army_mission_v1.py` → outmatched ⇒ readiness `reinforce`, primary_action `train`.

**UI Files:** `aurion_web/js/world.js` (banner + tile badge), `aurion_web/js/combat.js` (modal preview + Wait), i18n `map.missionOutmatched*`, `combat.wait`, `combat.losses.*`.

**Tests:** `test_first_conflict_guidance_v1.py` (+ stávající fog gate / fun cards regrese)

---

## Quick Action Preflight (fail-closed 400 před queue)

**Surface:** Žádná vlastní — mění kontrakt `POST /api/game/quick/{train,scout,raid}`: akce, kterou by tick stejně odmítl (barracks_required / food_deficit / no_scouts / no_troops), vrací 400 hned a command se NEzařadí. Hráč nikdy nevidí „klik → 200 → o tick později rejected ve feedu".

**SSOT pravidel:** `game/mvp/tick_runner.py` (TRAIN KROK 46 + P35.1, SCOUT_SEND, ATTACK no_troops) — preflight je jejich zrcadlo, NIKDY přísnější (militia bez kasáren projde; food guard jen při upkeep > 0).

**API:** `clients/game_api/quick_preflight.py` (`preflight_train/scout/raid`, vyhazuje `WriterError`) ← volá `clients/game_api/quick_actions_route.py` uvnitř write_command try-bloku (sdílí 400 + last_action_report větev).

**UI Files:** `aurion_web/js/shell.js` `apiPost()` (známý reason_code → i18n `reject.*` player copy), `aurion_web/js/api.js` `rejectReasonLabel()` (kód jako prefix/sufix zprávy, lidská zpráva prochází beze změny).

**Tests:** `test_quick_action_preflight_v1.py` (8: fail-closed + not-queued + happy paths + LAR), `test_play_html_command_contracts_v1.py` (fixture dostává scouty), golden loop gate krok `scout_fail_closed_no_scouts` + poctivá cesta barracks→train scout→scout.

---

## Bottom Nav — More menu (5 primárních vstupů)

**Surface:** Spodní nav = Village | Map | Army | Reports | More. Quests/Market/Expedition/Research/Kingdom žijí ve sklopeném More menu (`#navMoreMenu` UVNITŘ `#tabs` — delegace kliků v app.js je vázaná na `#tabs`, přesun ven by je odpojil). Tlačítka si drží původní id + data-modal/data-tab, takže surfacing guardy (`test_expedition_hall_v1`, `test_research_hall_v1`) zůstávají zelené.

**API:** žádné — čistě prezentace.

**UI Files:** `aurion_web/js/nav_more.js` (open/close, ESC, klik mimo, badge mirror `navMoreSyncBadge`), `aurion_web/play.html` (nav blok + sentinel `<!-- /navMoreMenu -->` pro testy), `aurion_web/play.css` (`.nav-more-menu`, `.ui-ic-tab-more`), `aurion_web/js/quests.js` `refreshQuestBadge` volá badge mirror; i18n `tab.more`.

**Tests:** `test_bottom_nav_more_v1.py` (7 statických kontraktů: 4+More primární zóna, položky v menu, aria toggle, ESC, badge mirror, i18n).

---

## Right Rail Hierarchy (current task → active orders → optional reward)

**Surface:** Pravý rail: taskmasterDock (jeden zlatý CTA = strategická akce) → activeOrdersDock → reward claim jen jako malý link na task kartě. Pravidlo: `claim_reward` NIKDY nepřebije enabled strategickou akci s api.

**SSOT:** `shell.js` `flowPrimaryAction()` (autorita výběru primární akce — guard test_single_primary_cta_v699 hlídá `a.primary||a.recommended` v prvních 500 znacích těla), `taskmaster_dock.js` (render + claim link), `active_orders.js` (empty state = výzva k akci: Build/Train/Scout → switchTab).

**Tests:** `test_active_orders_hierarchy_v1.py` (5), `test_single_primary_cta_*` (guardy zachovány).

---

## Report Same-Target Actions (Raid again / Scout again / Open target)

**Surface:** Battle/scout report karta nabízí tři akce vázané na koordináty VLASTNÍHO reportu; „Open target" přepne mapu + vycentruje, „Raid again" otevře připravený attack modal, „Scout again" pošle scout. Bez koordinát se řádek poctivě nerenderuje a chybějící backend next_action už NEfakuje generické „Open map".

**SSOT:** `game/mvp/player_feed_v1.py` — battle feed item dostává `target:{village_id,x,y}` (resolve z villages mapy, read-time projekce). `reports.js reportViewModel` preferuje explicitní `it.target` před regex-parsováním copy.

**UI Files:** `aurion_web/js/reports.js` (`reportTargetActionsHtml`, `wireReportTargetActions`, `reportCtaHtml` bez fake fallbacku), `play.css .report-target-actions`, i18n `report.action.raid_again/scout_again/open_target`.

**Tests:** `test_report_same_target_actions_v1.py` (7).

---

## Research Locked Screen (jeden CTA, ne šedá zeď)

**Surface:** Research tab bez postavené laboratoře ukazuje soustředěný locked hero (ikona + „Research locked" + 3 teaser unlocky z catalogu + jeden zlatý CTA „Build Research Lab") místo celého tech stromu zašedlého zámky. Plný strom se renderuje až po postavení labu (`has_lab`).

**SSOT:** `game/mvp/research_surface_v1.py` → `catalog` (kurátorský subset `_CATALOG_KEYS`), `has_lab`. Lab = `workshop` budova (`hasResearchLab()` v village.js).

**UI Files:** `aurion_web/js/research.js` (`researchLockedHtml` + `!rs.has_lab` větev v `renderResearchPanel` vrací před tree renderem; CTA → `switchTab('village')` + `selectBuildingPlot('workshop')`), `aurion-shell.css .research-locked*`, i18n `research.lockedTitle/lockedLead/lockedUnlocksLabel/buildLabCta`.

**Tests:** `test_research_locked_screen_v1.py` (4); guardy `test_research_hall_v1`, `test_implementation_todo_v6` (tree-rows string) zachovány.

---

## Nav Tabs = Buttons (a11y)

**Surface:** 4 primární nav taby (Village/Map/Army/Reports) jsou `<button type="button" class="tab">`, ne `<div>` — klávesnicově fokusovatelné + Enter/Space aktivace + button semantika pro AT. More button i sekundární vstupy už buttony byly.

**UI Files:** `aurion_web/play.html` (#tabs blok), `aurion_web/play.css` (`.tab` base: `appearance:none;font-family:inherit;text-align:left` — reset native button chrome, nulově-rizikový). Click delegace app.js `closest('.tab[data-tab]')` + `.on` toggle fungují na buttonech beze změny.

**Tests:** `test_nav_tabs_are_buttons_v1.py` (4); guardy hlídají jen atribut `data-tab` (ne tag) → zůstávají zelené. Follow-up (neuděláno): plný ARIA tablist/tab/tabpanel pattern.

---

## Map Filter Counts (legenda, ne debug strip)

**Surface:** Levý map filter bar má u každého filtru živý count (All 49, NPC 3, Dungeon 1…) z aktuálně VIDITELNÝCH dlaždic → čte se jako legenda, ne debug toggle.

**SSOT:** `aurion_web/js/world.js` `mapFilterCount(k)` — per-kategorie predikáty zrcadlící `tileMatchesMapFilter` (mine = `occupied_by===village_id`, stejné pravidlo jako paint loop world.js:489); zdroj `S.map.tiles`. Count = počet viditelných dlaždic kategorie (owned=0 když domácí dlaždice není ve viewportu — poctivé).

**UI Files:** world.js renderMapFilterBar (label+count spany, testid `map-filter-count-<k>`), aurion-shell.css `.map-filter-count` chip.

**Tests:** `test_map_filter_counts_v1.py` (3).

---

## Guards (Code Quality Tests)

**Surface:** Automated tests v `tests/` — každý guard kóduje uzavřené rozhodnutí. Červený guard = tvoje změna porušuje rozhodnutí; oprav kód, ne test.

**Test Files (výběr):**
- `tests/test_ui_no_inline_onclick_in_modules.py` - zakazuje `onclick="` v UI modulech
- `tests/test_no_bare_except_in_game_mvp.py` - zakazuje `except:` bez explicitních typů
- `tests/test_version_truth.py`, `tests/test_docs_current_version.py` - docs musí sedět s `VERSION.txt`
- `tests/test_layer_separation_contract_v1.py` - truth vrstvy nesmí importovat ops vrstvy
- `tests/test_single_primary_cta_*` - jeden zlatý CTA
- marker ban - žádné task markery / samostatné `...` v kódu a kanonických docs
- SFX disabled (`test_sfx_disabled`) - audio je owner-gated off

**Target Files:** UI moduly `aurion_web/js/*.js`, engine `game/mvp/*.py`, docs.

---

## Quick Reference: SSOT Locations

| Feature | SSOT File | API Endpoint | UI File (aurion_web) |
|---------|-----------|--------------|----------------------|
| Weekly stats | `game/mvp/weekly_stats.py` (`WEEKLY_BADGE_THRESHOLDS`) | `/api/game/state` → `stats.weekly` | `quests.js`, `taskmaster_dock.js` |
| Daily quest | `game/mvp/daily_quests.py` | `/api/game/state` → `daily_quest` | `quests.js`, `taskmaster_dock.js` |
| Battle/dungeon report | `reports/battle_*.json` | `/api/game/reports` | `reports.js`, `dungeon_hub.js` |
| Pain messages | `game/content/pain_messages_v1.json` | Report JSON | `reports.js` |
| Villager names | `game/content/villager_names_v1.json` | Report JSON | `reports.js` |
| Gear | `inventory.json` (equipped + items) | `/api/game/inventory` | `gear_panel.js` |
| Keys | `inventory.json` items `type:"key"` | `/api/game/inventory` | `gear_panel.js`, `dungeon_hub.js` |
| Unit train cost/time | `game/mvp/unit_economy.py` | `/api/game/status` → `unit_economy` | `army.js` (roster cost line) |
| Dungeon choice | `game/mvp/dungeon_raid.py` (breach/hold/gamble, legacy mapování) | `DUNGEON_RAID` | `dungeon_hub.js`, `combat.js` |

---

**Last Updated:** 2026-07-10  
**Maintainer:** Development team
