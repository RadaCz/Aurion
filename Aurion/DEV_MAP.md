# DEV_MAP.md - Kde co žije (SSOT Flow)

**Účel:** Rychlá reference pro vývojáře - kde najít SSOT, API, a UI implementaci pro každý feature.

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

## HUD (Weekly/Daily Goals)

**Surface:** HUD v `ui_tabs_impl.js` (weekly badge progress bars, daily/weekly goals)

**SSOT:** `/api/game/state` → `stats.weekly`, `stats.weekly_thresholds`, `daily_quest`

**API:** `game/mvp/status_cli.py` → `read_status_summary()` → vrací `stats.weekly`, `stats.weekly_thresholds`, `daily_quest`

**Backend Truth:**
- Weekly stats: `game/mvp/weekly_stats.py` → `WEEKLY_BADGE_THRESHOLDS`, `get_weekly_stats()`, `get_weekly_badges()`
- Daily quest: `game/mvp/daily_quests.py` → daily quest state

**UI Files:**
- `clients/telegram_mini_app/static/ui/ui_tabs_impl.js` (L314-385) - HUD render
- `clients/telegram_mini_app/static/ui/ui_core_impl.js` (L3169-3282) - `refreshAll()` → `/api/game/state`

**Data Flow:**
```
/api/game/state → window.__lastStatus → updateTravianTopFromStatus() → HUD render
```

---

## Dungeon End-of-Run Summary

**Surface:** End-of-run screen v `ui_dungeon.js` (loot, losses, villager names, key consumed, key drop, gear shard)

**SSOT:** Report JSON v `reports/battle_*.json`

**API:** `/api/game/reports` → vrací reports s `dungeon_room`, `dungeon_tier`, `choice`, `pain_messages`, `lost_villager_names`, `key_consumed`, `key_drop`, `gear_shard`, `net_gain`

**Backend Truth:**
- `game/mvp/dungeon_raid.py` → `apply_dungeon_raid()` → zapisuje report s kompletními daty
- `game/mvp/battle_v1.py` → `resolve_battle_v1()` → generuje `pain_messages`, `lost_villager_names`

**UI Files:**
- `clients/telegram_mini_app/static/ui/modules/ui_dungeon.js` (L5-33, L92-230) - `loadLastDungeonReport()`, end-of-run screen
- `clients/telegram_mini_app/static/ui/modules/ui_reports.js` - report rendering

**Data Flow:**
```
dungeon_raid.py → reports/battle_*.json → /api/game/reports → loadLastDungeonReport() → end-of-run summary
```

---

## NPC Seed (5,0) - DEV Mode Access

**Surface:** Map UI v `ui_map.js` (DEV click na tile 5,0)

**SSOT:** `game/mvp/tick_runner.py` → `init_workdir()` → vytváří `npc_village_0` na (5,0) s `owner_id="npc_0"`

**API:** `/api/game/village_at?x=5&y=0` (KROK 140) → vrací village data

**Backend Truth:**
- `game/mvp/tick_runner.py` (L395-430) - `init_workdir()` seed NPC
- `clients/game_api/service.py` (L1952-1981) - `/api/game/village_at` handler

**UI Files:**
- `clients/telegram_mini_app/static/ui/modules/ui_map.js` (L219-260) - DEV click handler, NPC panel render

**Data Flow:**
```
init_workdir() → villages.json (npc_village_0) → /api/game/village_at → DEV click (5,0) → NPC panel
```

---

## Weekly Badge Progress (Dungeon End Screen)

**Surface:** Delver progress banner v `ui_dungeon.js` (end-of-run screen)

**SSOT:** `/api/game/state` → `stats.weekly.dungeon_clears`, `stats.weekly_thresholds.dungeon_clears`

**API:** `game/mvp/status_cli.py` → `read_status_summary()` → vrací `stats.weekly`, `stats.weekly_thresholds`

**Backend Truth:**
- `game/mvp/weekly_stats.py` → `WEEKLY_BADGE_THRESHOLDS["dungeon_clears"]` = 3
- `game/mvp/dungeon_raid.py` (L917-924) → `increment_dungeon_clear()` po CLEARED

**UI Files:**
- `clients/telegram_mini_app/static/ui/modules/ui_dungeon.js` (L36-53, L200-230) - `loadWeeklyBadgeProgress()`, Delver banner

**Data Flow:**
```
dungeon_raid.py → increment_dungeon_clear() → weekly_stats.json → /api/game/state → loadWeeklyBadgeProgress() → Delver banner
```

---

## Guards (Code Quality Tests)

**Surface:** Automated tests v `tests/`

**SSOT:** Test files enforce invariants

**Test Files:**
- `tests/test_ui_no_inline_onclick_in_modules.py` - zakazuje `onclick="` v UI modulech
- `tests/test_no_bare_except_in_game_mvp.py` - zakazuje `except:` bez explicitních typů
- `tests/test_ui_hud_daily_source.py` - zakazuje `d.quests.daily`, vyžaduje `d.daily_quest`

**Target Files:**
- UI modules: `clients/telegram_mini_app/static/ui/modules/*.js`
- Game MVP: `game/mvp/*.py`
- HUD: `clients/telegram_mini_app/static/ui/ui_tabs_impl.js`

---

## Daily Quest Source

**Surface:** Daily goal v HUD (`ui_tabs_impl.js`)

**SSOT:** `/api/game/state` → `daily_quest`

**API:** `game/mvp/status_cli.py` → `read_status_summary()` → vrací `daily_quest` (z `game/mvp/daily_quests.py`)

**Backend Truth:**
- `game/mvp/daily_quests.py` - daily quest state management

**UI Files:**
- `clients/telegram_mini_app/static/ui/ui_tabs_impl.js` (L350-359) - daily goal render
- `clients/telegram_mini_app/static/ui/modules/ui_daily.js` - daily quest panel

**Data Flow:**
```
daily_quests.py → /api/game/state → window.__lastStatus → HUD daily goal
```

---

## Dungeon Choice Contract

**Surface:** Dungeon choice buttons v `ui_dungeon.js` (Breach/Hold/Gamble)

**SSOT:** Backend akceptuje `breach`, `hold`, `gamble` (KROK 100)

**API:** `DUNGEON_RAID` command → `game/mvp/dungeon_raid.py` → `apply_dungeon_raid()`

**Backend Truth:**
- `game/mvp/dungeon_raid.py` (L450-470) - choice mapping: `breach`/`hold`/`gamble` canonical, legacy `cautious`/`balanced`/`brutal` mapovány
- `game/mvp/battle_v1.py` - `apply_choice_modifiers()` aplikuje multipliers

**UI Files:**
- `clients/telegram_mini_app/static/ui/modules/ui_dungeon.js` (L245-270) - choice buttons s risk preview

**Data Flow:**
```
UI choice button → DUNGEON_RAID command → dungeon_raid.py → apply_choice_modifiers() → battle_v1.py
```

---

## Net Gain Calculation

**Surface:** End-of-run summary v `ui_dungeon.js`

**SSOT:** Report JSON → `net_gain.resources`, `net_gain.loot_total`, `net_gain.lost_value_estimate`

**API:** Report v `reports/battle_*.json` obsahuje `net_gain` dict

**Backend Truth:**
- `game/mvp/dungeon_raid.py` (L926-940) - počítá `net_gain = loot_total - lost_value_estimate`

**UI Files:**
- `clients/telegram_mini_app/static/ui/modules/ui_dungeon.js` (L179-186) - net gain display

**Data Flow:**
```
dungeon_raid.py → report.net_gain → loadLastDungeonReport() → end-of-run summary
```

---

## Pain Messages & Lost Villager Names

**Surface:** Battle reports v `ui_reports.js` (top of report)

**SSOT:** Report JSON → `pain_messages.attacker`, `lost_villager_names.attacker`

**API:** Report v `reports/battle_*.json` obsahuje `pain_messages`, `lost_villager_names`

**Backend Truth:**
- `game/mvp/battle_v1.py` - generuje `pain_messages` z `game/content/pain_messages_v1.json`
- `game/mvp/battle_v1.py` - generuje `lost_villager_names` z `game/content/villager_names_v1.json`

**UI Files:**
- `clients/telegram_mini_app/static/ui/modules/ui_reports.js` - report rendering (top section)

**Data Flow:**
```
battle_v1.py → pain_messages + lost_villager_names → report JSON → ui_reports.js → top of report
```

---

## Key Economy

**Surface:** Dungeon key gating, market trading, inventory

**SSOT:** `inventory.json` → `items[]` s `type: "key"`

**API:** 
- `/api/game/inventory` - vrací inventory
- Market trades keys jako items

**Backend Truth:**
- `game/mvp/dungeon_raid.py` (L550-570) - key check pro Tier 3+, key consumption
- `game/mvp/dungeon_raid.py` (L615-665) - key drops z dungeons
- `game/mvp/market.py` - key trading

**UI Files:**
- `clients/telegram_mini_app/static/ui/modules/ui_dungeon.js` - key gate message, key consumed banner
- `clients/telegram_mini_app/static/ui/modules/ui_gear.js` - inventory display

**Data Flow:**
```
dungeon_raid.py → key check → inventory.json → key consumed → key drop → inventory.json
```

---

## Gear System

**Surface:** Gear panel v `ui_gear.js` (equipped slots, stash, preview)

**SSOT:** `inventory.json` → `equipped: {head, body, weapon}`, `items[]` s `type: "gear"`

**API:** 
- `EQUIP_GEAR` / `UNEQUIP_GEAR` commands
- `/api/game/inventory` - vrací inventory

**Backend Truth:**
- `game/mvp/tick_runner.py` - `EQUIP_GEAR`/`UNEQUIP_GEAR` handlers (locked v PLAY mode)
- `game/mvp/battle_v1.py` - gear affixes ovlivňují battle (KROK 95)

**UI Files:**
- `clients/telegram_mini_app/static/ui/modules/ui_gear.js` - gear panel, preview values (locked v PLAY)

**Data Flow:**
```
inventory.json → equipped → battle_v1.py → gear modifiers → battle outcome
```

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

## Quick Reference: SSOT Locations

| Feature | SSOT File | API Endpoint | UI File |
|---------|-----------|--------------|---------|
| Weekly stats | `weekly_stats.json` | `/api/game/state` → `stats.weekly` | `ui_tabs_impl.js` |
| Weekly thresholds | `game/mvp/weekly_stats.py` → `WEEKLY_BADGE_THRESHOLDS` | `/api/game/state` → `stats.weekly_thresholds` | `ui_tabs_impl.js`, `ui_dungeon.js` |
| Daily quest | `game/mvp/daily_quests.py` | `/api/game/state` → `daily_quest` | `ui_tabs_impl.js`, `ui_daily.js` |
| Dungeon report | `reports/battle_*.json` | `/api/game/reports` | `ui_dungeon.js`, `ui_reports.js` |
| NPC village (5,0) | `villages.json` (npc_village_0) | `/api/game/village_at?x=5&y=0` | `ui_map.js` |
| Pain messages | `game/content/pain_messages_v1.json` | Report JSON | `ui_reports.js` |
| Villager names | `game/content/villager_names_v1.json` | Report JSON | `ui_reports.js` |
| Gear | `inventory.json` | `/api/game/inventory` | `ui_gear.js` |
| Unit train cost/time | `game/mvp/unit_economy.py` | `/api/game/status` → `unit_economy` | `aurion_web/js/army.js` (roster cost line) |
| Keys | `inventory.json` | `/api/game/inventory` | `ui_gear.js`, `ui_dungeon.js` |

---

**Last Updated:** KROK 143-147  
**Maintainer:** Development team
