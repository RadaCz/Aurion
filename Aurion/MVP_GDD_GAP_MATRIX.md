# MVP GDD Gap Matrix — Aurion 598
**Date:** 2026-06-10  
**Baseline:** GREEN (1277 passed, 1 skipped)  
**Source GDD:** `docs/MVP.md`, `docs/gdd_v2_canon/MVP_SCOPE.md`  
**Scope:** Read-only audit — zero runtime files changed.

---

## Legenda stavů

| Stav | Popis |
|------|-------|
| **implemented** | Backend command+logic+test existují; průchodné v tick |
| **partial** | Část logiky implementována, ale chybí frontend/test/edge case |
| **missing** | V GDD definováno, v kódu nenalezeno |
| **blocked** | Závisí na jiné části, která chybí |

---

## E1 — Vesnice: kompletní?

**Stav: IMPLEMENTED**

| Komponenta | Soubor | Poznámka |
|------------|--------|---------|
| Zakládání vesnice | `FOUND_VILLAGE` / `REGISTER` command | once-per-player, tick |
| Suroviny + capy | `game/mvp/production_engine.py` | wood/clay/iron/food |
| Build queue | `game/mvp/tick_runner.py` → `BUILD`, `VILLAGE_BUILD_START` | |
| Train queue | `tick_runner.py` → `TRAIN` | unit=militia |
| Status endpoint | `game/mvp/status_cli.py` (1 452 ř.) | |
| MVP buildingů (5) | HQ, Lumber Mill, Clay Pit, Iron Mine, Barracks | v `game/config/mvp_balance.json` |

**Frontend:** village overview **PARTIAL** (viz MVP_IMPLEMENTATION_STATUS.md)

---

## E2 — Resources: kompletní?

**Stav: IMPLEMENTED**

| Komponenta | Soubor | Poznámka |
|------------|--------|---------|
| Produkce per tick | `game/mvp/production_engine.py` | deterministická |
| Capy | `production_engine.py` | no negative resources |
| Economy governor | `game/mvp/economy_governor.py` | |
| Costs | `game/mvp/economy_costs.py` | |
| Balance config | `game/config/mvp_balance.json` | data-driven |

---

## E3 — Build queue: kompletní?

**Stav: IMPLEMENTED**

| Komponenta | Soubor | Poznámka |
|------------|--------|---------|
| Enqueue | `BUILD` + `VILLAGE_BUILD_START` | obě varianty |
| Processing | `tick_runner.py` → `_run_tick_locked` | tick-driven |
| Preview | `/api/game/build_preview` endpoint | |
| Cost check | `/api/game/build_cost` endpoint | |
| Duplicate guard | `tests/test_build_queue_never_duplicates_active_in_queue_v1.py` | |

**Frontend:** build screen **PARTIAL**

---

## E4 — Hero: kompletní?

**Stav: PARTIAL**

| Komponenta | Soubor | Stav |
|------------|--------|------|
| Tvorba hrdiny | `HERO_CREATE` command | implemented |
| Stat allocation | `HERO_ALLOCATE_STATS` | implemented |
| Class system | `HERO_SET_CLASS`, `HERO_BUY_PERK` | implemented (alpha) |
| Gear/inventory | `EQUIP_GEAR`, `UNEQUIP_GEAR`, `HERO_EQUIP_ITEM` | implemented |
| Spellbook | `HERO_SET_SPELL_LOADOUT`, `SPELL_CAST`, `HERO_CAST_SPELL` | implemented |
| Fatigue | `HERO_REST` | implemented (alpha) |
| Hero market | `game/mvp/hero_market_mvp_v1.py`, `HERO_MARKET_BUY/LIST` | implemented |
| Hero na mapě | `TRAVEL_START` → players.x/y | implemented |
| Hrdina v dungeonu | `DUNGEON_ENTER.hero_id` | implemented |
| Hrdina ve squad | `EQUIP_VILLAGERS`, `GEAR_TRANSFORM` | partial |

**Gap:** Hero v squad (DUNGEON_ENTER payload schema vyžaduje hero_id+squad, ale squad binding je v alpha stavu)

---

## E5 — Squads: kompletní?

**Stav: PARTIAL**

| Komponenta | Soubor | Stav |
|------------|--------|------|
| Squad CLI | `game/mvp/squads_cli.py` (300 ř.) | implemented |
| Squad endpoint | `/api/game/squads` | implemented |
| Squad v dungeonu | `DUNGEON_ENTER.squad{militia,archer}` | implemented (x/y surface) |
| Gear-based squad | `GEAR_TRANSFORM`, `EQUIP_VILLAGERS` | partial |
| Squad PvP | `ATTACK.troops` dict | implemented |

**Gap:** Gear-based squad transformation (GEAR_TRANSFORM) existuje jako command, ale GDD specifikace komplexní squad buildů je jen částečně pokryta testy.

---

## E6 — Gear transformation: kompletní?

**Stav: IMPLEMENTED**

| Komponenta | Soubor | Stav |
|------------|--------|------|
| GEAR_TRANSFORM command | `commands.py` | implemented |
| Craft z blueprintu | `CRAFT_ITEM`, `CRAFT_UNIT_GEAR` | implemented |
| Craft z shardů | `CRAFT_HERO_GEAR_FROM_SHARDS` | implemented |
| Salvage | `SALVAGE_ITEM` | implemented |
| Enchant | `ENCHANT_ITEM` | implemented |
| Item registry | `game/mvp/item_registry.py` | implemented |

---

## E7 — PvE dungeon: kompletní?

**Stav: IMPLEMENTED**

| Komponenta | Soubor | Stav |
|------------|--------|------|
| Dungeon entry | `DUNGEON_ENTER` (x/y surface) | implemented (hotfix 598) |
| Dungeon raid | `game/mvp/dungeon_raid.py` (1 519 ř.), `DUNGEON_RAID` | implemented |
| Dungeon run | `dungeons.json` via `apply_dungeon_raid` | implemented |
| Dungeon templates | `/api/game/dungeon_templates` | implemented |
| Dungeon navigator | `/api/game/dungeons/navigator` | implemented |
| Drop tables | `tests/test_dungeon_drop_tables_used_v1.py` | implemented |
| POI server-side verify | `test_dungeon_enter_does_not_trust_client_poi.py` | implemented |
| x/y payload | `test_dungeon_enter_xy_payload_v1.py` | implemented (hotfix 598) |
| PvE expedition | `game/mvp/pve_expedition_mvp_v1.py` | implemented |

---

## E8 — PvP basic: kompletní?

**Stav: IMPLEMENTED**

| Komponenta | Soubor | Stav |
|------------|--------|------|
| ATTACK command | tick_runner + `ATTACK`/`BATTLE_START` | implemented |
| Battle resolve | `game/mvp/battle_v1.py` (1 161 ř.) | implemented |
| Battle report | `battle_report_v0` → reports/ | implemented |
| Battle replay | `battle_replay_v0` → replays/ | implemented |
| Async only | tick-based, žádný real-time PvP | implemented |
| Raids | `game/mvp/raids.py` (530 ř.) | implemented |
| PvP rating | `game/mvp/pvp_rating_v1.py` | implemented |
| Siege | `SIEGE_START/BREACH/CANCEL/REINFORCE/SORTIE` | implemented |
| War | `WAR_DECLARE/ACCEPT/SURRENDER`, `game/mvp/wars.py` | implemented |

---

## E9 — Crafting/shards: kompletní?

**Stav: IMPLEMENTED**

| Komponenta | Soubor | Stav |
|------------|--------|------|
| Crafting endpoint | `/api/game/crafting` | implemented |
| Shard system | `CRAFT_HERO_GEAR_FROM_SHARDS`, `SALVAGE_ITEM` | implemented |
| Blueprint crafting | `CRAFT_ITEM` | implemented |
| Unit gear | `CRAFT_UNIT_GEAR`, `CRAFT_UNIT_WEAPON` | implemented |
| Alchemy | `ALCHEMY_COMBINE` | implemented |
| Enchanting | `ENCHANT_ITEM` | implemented |

---

## E10 — Mafia basic: kompletní?

**Stav: PARTIAL**

| Komponenta | Soubor | Stav |
|------------|--------|------|
| Extort | `MAFIA_EXTORT` (vyžaduje mafia_hq) | implemented (alpha) |
| Infiltrate | `MAFIA_INFILTRATE` (vyžaduje mafia_hq) | implemented (alpha) |
| Sabotage | `MAFIA_SABOTAGE` (vyžaduje mafia_hq) | implemented (alpha) |
| Mafia endpoint | `/api/game/mafia` | implemented |
| Mafia HQ building | data-driven gate | partial |
| Mafia tests | nebyly nalezeny specializované testy | **missing tests** |

**Gap:** Mafia základní flow existuje jako commandy v alpha, ale není doprovázen dedicovaným testem. Žádný `test_mafia_*.py` v tests/.

---

## E11 — Research basic: kompletní?

**Stav: IMPLEMENTED**

| Komponenta | Soubor | Stav |
|------------|--------|------|
| Research start | `RESEARCH_START` | implemented |
| Research claim | `RESEARCH_CLAIM` | implemented |
| Research books | `RESEARCH_BOOK_APPLY`, `game/mvp/research_books.py` | implemented |
| Research effects | `game/mvp/research_effects_v1.py` | implemented |
| Research identity | `game/mvp/research_identity.py` | implemented |
| Tech notes | `TECH_NOTE_USE` | implemented |
| Research endpoint | `/api/game/research`, `/api/game/research/effects` | implemented |

---

## E12 — DAO basic: kompletní?

**Stav: IMPLEMENTED**

| Komponenta | Soubor | Stav |
|------------|--------|------|
| Propose | `DAO_PROPOSE` | implemented |
| Vote | `DAO_VOTE` | implemented |
| Engine | `game/mvp/dao_engine_v1.py` (308 ř.) | implemented |
| Guardrails | `game/mvp/dao_guardrails.py` (517 ř.) | implemented |
| Governance read | `game/mvp/governance_read.py` | implemented |
| Proposals endpoint | `/api/dao/proposals` (hotfix 598: real data) | implemented |
| Constitution delay | `game/mvp/constitution_snapshot_v1.py` | implemented |
| Enactments | `game/mvp/dao_enactments.py`, `/api/game/dao/enactments` | implemented |
| Tests | `test_dao_v1.py`, `test_dao_governance_v1.py`, `test_dao_guardrails.py` | implemented |
| xdist isolation | `test_dao_rate_limit_xdist_isolation_v1.py` (hotfix 598) | implemented |

---

## E13 — Telegram text UI: kompletní?

**Stav: PARTIAL**

| Komponenta | Soubor | Stav |
|------------|--------|------|
| Bot core | `clients/telegram_bot/bot.py` (878 ř.) | implemented |
| Auth | `clients/game_api/telegram_auth.py` | implemented |
| Intent mapping | `clients/telegram_bot/mapping.py`, `intents.py` | implemented |
| player_id = tg_<id> | `docs/game_canon/TELEGRAM_FLOW.md` | implemented |
| Idempotency (client_request_id) | `TELEGRAM_FLOW.md` | implemented |
| Status text output | `game/mvp/status_cli.py` | implemented |
| Reports text output | `game/mvp/reports_cli.py` | implemented |
| DAO text output | `governance_read.py`, `format_proposal_summary` | implemented |
| Bot runner script | `scripts/game/run_telegram_bot.cmd` | implemented |
| Tests | `test_game_telegram_flow_contract.py`, `test_telegram_intents_mapping.py` | implemented |
| MiniApp / WebApp | `aurion_web/game/` → Phaser frontend | partial |
| Inline keyboard UX | bot.py | partial |

**Gap:** MiniApp WebApp integrace je partial — Phaser frontend existuje, ale `aurion_web/index.html` Play Now odkaz byl až v hotfixu 598 opraven na `/game/?autostart=1`. Inline keyboard UX v bot.py je základní.

---

## Souhrn GDD gap matice

| # | Oblast | Stav | Hlavní gap |
|---|--------|------|-----------|
| E1 | Vesnice | **implemented** | Frontend PARTIAL |
| E2 | Resources | **implemented** | — |
| E3 | Build queue | **implemented** | Frontend PARTIAL |
| E4 | Hero | **partial** | Squad binding alpha |
| E5 | Squads | **partial** | Gear-based squady nedokončeny |
| E6 | Gear transformation | **implemented** | — |
| E7 | PvE dungeon | **implemented** | hotfix 598 opravil x/y surface |
| E8 | PvP basic | **implemented** | — |
| E9 | Crafting/shards | **implemented** | — |
| E10 | Mafia basic | **partial** | Chybí dedicované testy |
| E11 | Research basic | **implemented** | — |
| E12 | DAO basic | **implemented** | hotfix 598 opravil proposals endpoint |
| E13 | Telegram text UI | **partial** | MiniApp/WebApp partial; inline kbd basic |

**MVP core loop (GDD def-of-done):**  
`FOUND_VILLAGE → BUILD/TRAIN → ATTACK → REPORTS` — **IMPLEMENTED a deterministický**

**Bloky před beta-ready:**
1. Frontend build/reports/replay screens (UI only, backend OK)
2. Squad/gear binding kompletní test coverage
3. Mafia dedicované testy
4. 11 duplicitních path-branches v service.py
5. Test ownership 0 % (všechny testy = "unassigned")
