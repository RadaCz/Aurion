# Architecture Audit — Aurion 598
**Date:** 2026-06-10  
**Baseline:** GREEN (1277 passed, 1 skipped)  
**Scope:** Read-only — zero runtime files changed.

---

## B1 — Architecture overview

### 3 vrstvy
| Vrstva | Soubory | Role |
|--------|---------|------|
| `aurion_core/` | locked | Deterministický truth engine (canonical JSON, tick→truth→proof) |
| `game/mvp/` | mutable | Game logic: tick_runner, commands, battle, dungeon, market, … |
| `clients/game_api/service.py` | mutable | HTTP API gateway (port 8098) — monolitický dispatcher |
| `studio/http_api.py` | mutable | Studio API (port 8099) |
| `aurion_web/` | static | Frontend HTML/JS stránky |

### Klíčové invarianty (GDD)
- Žádný `time/random/uuid` v `aurion_core/`, `game/`, `studio/`
- Exception handling: sentinel pattern — NIKDY `except … pass/continue`
- Každá state-change operace přes canonical JSON
- `TEST_MANIFEST.json` a `GOLD_0.md` se regenerují po změnách

---

## B2 — Top 20 největších funkcí (projekt, bez venv)

| Řádků | Soubor | Funkce | Od řádku |
|------:|--------|--------|--------:|
| 8 004 | `game/mvp/tick_runner.py` | `apply_command` | 2 504 |
| 7 533 | `clients/game_api/service.py` | `do_GET` | 3 951 |
| 2 656 | `clients/game_api/service.py` | `do_POST` | 11 485 |
| 2 155 | `game/mvp/tick_runner.py` | `_run_tick_locked` | 11 966 |
| 1 046 | `game/mvp/battle_v1.py` | `resolve_battle_v1` | 115 |
| 1 023 | `game/mvp/dungeon_raid.py` | `apply_dungeon_raid` | 497 |
|   944 | `game/mvp/status_cli.py` | `read_status_summary` | 509 |
|   848 | `studio/http_api.py` | `do_GET` | 370 |
|   813 | `aurion/tools/oracle_openai_poll_cli.py` | `main` | 130 |
|   790 | `game/mvp/season_v1.py` | `write_season_end_export` | 473 |
|   723 | `aurion/ops/progress_proof_v1.py` | `compute_objectives_v1` | 131 |
|   700 | `tools/scoreboard_verify.py` | `_run_collectors` | 377 |
|   685 | `legacy_factory_src/factory/factory.py` | `run_factory_loop` | 69 |
|   679 | `game/mvp/market.py` | `accept_offer` | 937 |
|   669 | `aurion/tools/backlog_loop_cli.py` | `_run_one` | 692 |
|   651 | `game/mvp/tick_runner.py` | `_resolve_battle` | 10 725 |
|   595 | `tools/sd/run_promptbook.py` | `main` | 465 |
|   505 | `game/mvp/tick_runner.py` | `apply_event` | 11 451 |
|   504 | `game/alpha/expeditions.py` | `apply_expedition_choose` | 589 |
|   490 | `aurion/tools/oracle_queue.py` | `ingest_oracle_inbox` | 408 |

**BLOCKER:** `apply_command` (8 004 ř.) a `do_GET` (7 533 ř.) jsou dvě největší funkce v projektu.  
`tick_runner.py` celkem: **14 274 řádků**. `service.py` celkem: **14 215 řádků**.

---

## B3 — Endpoint mapa service.py (159 path-branches)

> Skript detekoval method jako "?" u většiny větví, protože `do_GET`/`do_POST` jsou definovány
> jednou a celá 7 500-řádková funkce je pod nimi. HTTP metoda je tedy kontextuálně implicitní.

### Duplicitní path-branches (BLOCKER)
Tyto cesty jsou dispatchovány dvakrát — druhá větev překryje nebo tiše ignoruje první:

| Path | 1. výskyt | 2. výskyt |
|------|----------:|----------:|
| `/api/game/ops/status` | L 4251 | L 5196 |
| `/api/game/activity` | L 4116 | L 5273 |
| `/api/dao/proposals` | L 4452 | L 11 439 |
| `/api/game/village` | L 6111 | L 11 398 |
| `/api/game/reports` | L 3974 | L 7975 |
| `/api/game/season` | L 5285 | L 6054 |

### Kompletní seznam (GET-side, L3951+)
```
L  3969  /api/status
L  3971  /api/game/state
L  3974  /api/reports                    ← DUP1
L  3997  /api/game/meta/hud
L  4008  /api/game/export
L  4050  /api/game/onboarding/state
L  4116  /api/game/activity              ← DUP1
L  4120  /api/game/ops/key_audit
L  4141  /api/game/ops/key_economy
L  4164  /api/game/alliance_wars
L  4251  /api/game/ops/status            ← DUP1
L  4307  /api/game/territory
L  4350  /api/game/threat
L  4434  /api/game/metrics
L  4452  /api/dao/proposals              ← DUP1
L  4468  /api/game/spawn/options
L  4488  /api/health
L  4523  /api/game/ops/summary
L  4980  /api/game/sessions
L  4999  /api/game/alliances
L  5040  /api/game/market/offers
L  5066  /api/game/market/locks
L  5092  /api/game/trade_journal/health
L  5131  /api/wallet/balance
L  5144  /api/game/metrics/daily
L  5169  /api/game/activity/health
L  5196  /api/game/ops/status            ← DUP2
L  5273  /api/game/activity              ← DUP2
L  5285  /api/game/season                ← DUP1
L  5357  /api/game/health
L  5439  /api/game/errors
L  5454  /api/game/season_end_report
L  5475  /api/game/season/end_state
L  5487  /api/game/season/scores
L  5499  /api/game/season/archive/list
L  5533  /api/game/season/claim
L  5581  /api/game/support_bundle
L  5607  /api/game/tick_summary
L  5614  /api/game/village_at
L  5660  /api/game/villages
L  5692  /api/game/world_map
L  5869  /api/game/catalog
L  5907  /api/game/crafting
L  5919  /api/game/shop/catalog
L  5926  /api/game/command_result
L  5942  /api/game/workdir_check
L  5956  /api/game/leaderboard
L  6054  /api/game/season                ← DUP2
L  6065  /api/game/season/status
L  6104  /api/game/proposals
L  6111  /api/game/village               ← DUP1
L  6172  /api/game/quests/claim
L  6207  /api/game/quests
L  6237  /api/game/ui/ping
L  6283  /api/game/daily
L  6305  /api/game/daily/claim
L  6336  /api/game/weekly
L  6356  /api/game/weekly/claim
L  6392  /api/game/demo/new_player_60s
L  6590  /api/game/progression_guard
L  6612  /api/game/season/objectives
L  6628  /api/game/reports/explain
L  6667  /api/game/status
L  6702  /api/game/tutorial
L  6825  /api/game/factions
L  6835  /api/game/research/effects
L  6864  /api/game/research
L  6879  /api/game/spells
L  6939  /api/game/hero
L  7003  /api/game/mafia
L  7036  /api/game/squads
L  7063  /api/game/inventory
L  7092  /api/game/expedition_templates
L  7116  /api/game/dungeon_templates
L  7132  /api/game/season_quests
L  7149  /api/game/season/content
L  7192  /api/game/dungeons
L  7244  /api/game/expeditions/dd_state
L  7255  /api/game/dungeon_run
L  7287  /api/game/dungeons/state
L  7432  /api/game/dungeons/navigator
L  7580  /api/game/dungeons/recent
L  7772  /api/game/expeditions
L  7926  /api/game/belief/summary
L  7975  /api/game/reports               ← DUP2
L  8001  /api/game/reports/recent
L  8133  /api/game/events
L  8197  /api/game/inbox
L  8346  /api/game/replay
L  8408  /api/game/dev_balance
L  8433  /api/game/dev_balance_profile
L  8459  /api/game/dev_balance_export
L  8491  /api/game/demo_new_player
L  8654  /api/game/alliance/create
L  8684  /api/game/alliance/join
L  8714  /api/game/market/create_offer
L  8745  /api/game/market/list_offers
L  8772  /api/game/market/accept_offer
L  8823  /api/game/dev_seed_demo
L  8843  /api/game/report
L  8870  /api/game/build_cost
L  8890  /api/game/build_preview
L  8910  /api/game/dao/proposals
L  8956  /api/game/dao/effective_params
L  8971  /api/game/dao/enactments
L  8989  /api/game/pve/cadence
L  9010  /api/game/ops/metrics
L  9026  /api/game/profile
L  9112  /api/game/me
L  9126  /api/game/map
L  9198  /api/ops/support_bundle/download
L  9241  /api/ops/events_since
L  9292  /api/ops/outbox_since
L  9376  /api/game/village/state
L  9431  /api/game/map/tile_explain
L 11356  /api/game/regions
L 11378  /api/game/regions/player
L 11398  /api/game/village               ← DUP2
L 11439  /api/dao/proposals              ← DUP2
```

POST-side (L11485+): `do_POST` je ~2 656 řádků, dispatching zbývajících write-endpointů
(login, register, commands, payments, dao/vote, beta/start, weekly/claim, …)

---

## B4 — Command mapa tick_runner.py

**Celkem 76 platných příkazů** definovaných v `game/mvp/commands.py` (COMMAND_SET):

```
ALCHEMY_COMBINE       ALLIANCE_SPEND        ALLIANCE_WAR_ACCEPT
ALLIANCE_WAR_DECLARE  ALLIANCE_WAR_SURRENDER ATTACK
BATTLE_START          BUILD                 CAPTURE_TILE
CLAIM_DAILY_REWARD    CLAIM_NAME            CLAIM_REWARD
CLAIM_TILE            CLAIM_WEEKLY_REWARD   CONQUER_VILLAGE
CRAFT_HERO_GEAR_FROM_SHARDS  CRAFT_ITEM    CRAFT_UNIT_GEAR
CRAFT_UNIT_WEAPON     DAO_PROPOSE           DAO_VOTE
DEV_RESET_HERO        DUNGEON_CHOOSE        DUNGEON_ENTER
DUNGEON_RAID          DUNGEON_START         ENCHANT_ITEM
EQUIP_GEAR            EQUIP_VILLAGERS       EXPEDITION
EXPEDITION_CHOOSE     EXPEDITION_CLAIM      EXPEDITION_SEND
EXPEDITION_START      FOUND_VILLAGE         GEAR_TRANSFORM
HERO_ALLOCATE_STATS   HERO_BUY_PERK         HERO_CAST_SPELL
HERO_CREATE           HERO_EQUIP_ITEM       HERO_MARKET_BUY
HERO_MARKET_LIST      HERO_PERK_SPEND       HERO_REST
HERO_SET_CLASS        HERO_SET_SPELL_LOADOUT HERO_UNEQUIP_SLOT
MAFIA_EXTORT          MAFIA_INFILTRATE      MAFIA_SABOTAGE
REGISTER              RESEARCH_BOOK_APPLY   RESEARCH_CLAIM
RESEARCH_START        RESETTLE_VILLAGE      SALVAGE_ITEM
SCAN_AREA             SCOUT_SEND            SET_DEFAULT_DEFENSE_TACTIC
SHOP_PURCHASE         SIEGE_BREACH          SIEGE_CANCEL
SIEGE_REINFORCE       SIEGE_START           SORTIE
SPELL_CAST            SPELL_SCROLL_USE      TECH_NOTE_USE
TRAIN                 TRAVEL_START          UNEQUIP_GEAR
VILLAGER_ALLOCATE     VILLAGE_BUILD_START   VILLAGE_UPGRADE_START
WAR_ACCEPT            WAR_DECLARE           WAR_SURRENDER
```

**apply_command** (L2504–L10508, 8 004 řádků) — dispatch přes `ctype == "..."` větve  
**BLOCKER:** Žádný nový command nesmí být vložen přímo do `apply_command` bez izolovaného helperu + testu.

---

## B5 — Test owner backlog

| Metrika | Hodnota |
|---------|---------|
| Celkem testů | 1 191 |
| Celkem assertů | 5 064 |
| Owner = "unassigned" | **1 191 / 1 191 (100 %)** |
| Scope = UNSET | **1 191 / 1 191 (100 %)** |

### Kategorie (z TEST_MANIFEST)
| Kategorie | Počet |
|-----------|------:|
| `laws` | 1 038 |
| `historical` | 62 |
| `loops` | 50 |
| `economy` | 41 |

### Prioritní ownership backlog (návrh přiřazení)
| Rozsah | Soubory (pattern) | Navrhovaný owner | Scope |
|--------|-------------------|-----------------|-------|
| e2e smoke | `test_game_http_e2e_smoke_v1.py` | game-api | e2e |
| manifest | `test_freeze_manifest_verify.py`, `test_test_manifest_v1.py` | ci | manifest |
| economy | `test_economy_*.py` | economy | economy |
| DAO | `test_dao_*.py` | governance | dao |
| UI contract | `test_player_belief_ui_contract.py`, `test_portal_*.py` | frontend | ui-contract |
| command | `test_command_*.py` | command-core | command |
| battle/dungeon | `test_battle_*.py`, `test_dungeon_*.py` | pve | pve |

---

## B6 — Legacy quarantine kandidáti

### Risky patterns (scan: `legacy_factory_src/`, `tools/`)
| Pattern | Výskyty |
|---------|--------:|
| `wall_clock` (time.time, datetime.now) | 118 |
| `silent_pass` (except…: pass) | 41 |
| `broad_except` | 7 |
| `uuid_call` | 6 |
| **Celkem** | **172** |

### Top soubory dle rizikových výskytů
| Soubor | Výskyty |
|--------|--------:|
| `legacy_factory_src/factory/canonical_runner.py` | 17 |
| `legacy_factory_src/factory/settle_detector.py` | 17 |
| `legacy_factory_src/factory/factory_run.py` | 16 |
| `legacy_factory_src/core/reference_implementation.py` | 9 |
| `legacy_factory_src/core/aurion_core.py` | 7 |
| `legacy_factory_src/factory/proof.py` | 6 |
| `legacy_factory_src/factory/enforcement.py` | 5 |
| `legacy_factory_src/factory/audit_hygiene.py` | 5 |
| `legacy_factory_src/factory/workspace_jail.py` | 5 |
| `tools/blackout_test.py` | 5 |
| `tools/game_export_e2e_proof.py` | 5 |

**Doporučení:** Tyto soubory jsou mimo test-gate (nejsou importovány locked runtime). Nepřepisovat hromadně. Nejprve pouze report (tato sekce). Přepsat při první přirozené příležitosti (B6 → Fáze C/D).

---

## Souhrn blokerů

| # | Blocker | Soubor | Metrika |
|---|---------|--------|---------|
| 1 | `service.py` příliš velký | `clients/game_api/service.py` | 14 215 ř., `do_GET` 7 533 ř. |
| 2 | `tick_runner.py` příliš velký | `game/mvp/tick_runner.py` | 14 274 ř., `apply_command` 8 004 ř. |
| 3 | Test ownership = 0 % | `tests/TEST_MANIFEST.json` | 1 191 / 1 191 unassigned |
| 4 | Legacy risky patterns | `legacy_factory_src/`, `tools/` | 172 výskytů |
| 5 | **Duplicitní path branches** | `service.py` | 6 cest definovaných 2× |

---

## Exit gate — Fáze B

- [x] Žádný runtime soubor nebyl změněn
- [x] Žádný test soubor nebyl změněn
- [x] `architecture_audit_598.md` existuje
- [ ] pytest stále zelený ← ověř po commitu dokumentu
