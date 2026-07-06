# GAME UI MAP

> **STATUS:** CURRENT UI MAP  
> **Canonical player UI:** `aurion_web/play.html`  
> **JS modules:** `aurion_web/js/*.js`  
> Telegram is secondary, not primary.

This document maps **player-facing UI surfaces** (web play client + secondary Telegram twin) to the underlying API and game concepts.
It is intended as a navigation reference for development and QA.

## Global
- Mode: Web play client primary
- Core API base: `clients/game_api/service.py`
- Main UI bundle: `aurion_web/play.html` + `aurion_web/js/*.js`
- Telegram Mini App: secondary twin / parity target (`clients/telegram_mini_app/static/index.html`)

---

## Registration
**Purpose:** create player + village
- UI: `Registration` card (`registerCard`)
- Fields: player name (nickname), village name, faction, spawn tile
- API: `POST /api/game/register`
- Notes: requires `client_request_id`; applied by tick

---

## Map
**Purpose:** world navigation, fog-of-war, POI interactions
- UI: Map grid, tile details, scan controls
- API:
  - `GET /api/game/map`
  - `GET /api/game/world_map`
  - `POST /api/game/command` (SCAN_AREA, ATTACK_TILE, ...)
- Concepts: tiles, POIs (dungeon), cooldowns, seen vs scanned

---

## Village
**Purpose:** production + building + training
- UI: village home/actions, build queue, train queue
- API:
  - `GET /api/game/me`
  - `POST /api/game/command` (BUILD, TRAIN, ...)
- Concepts: resources, buildings, queues, villagers/production multipliers

---

## Combat & Reports
**Purpose:** view outcomes and deterministic replays
- UI: activity / reports panels
- API:
  - `GET /api/game/reports`
  - `GET /api/game/report?id=...`
- Concepts: battle timeline, tactics, replay determinism

---

## Dungeons
**Purpose:** PvE risk/reward with keys and cooldowns
- UI: map tile → dungeon actions; report viewer
- API:
  - `POST /api/game/command` (DUNGEON_ENTER, DUNGEON_CHOOSE, ...)
- Concepts: tier, key gating, cooldown precedence, losses, loot routing to ledger

---

## Expeditions (DnD text)
**Purpose:** lightweight narrative PvE loop
- UI: expedition run controls, result report
- API:
  - `POST /api/game/command` (EXPEDITION_START/CHOOSE/RESOLVE)
- Concepts: templates, deterministic choices, rewards through ledger

---

## Hero
**Purpose:** hero progression and loadout
- UI: hero stats, fatigue, inventory, salvage/crafting entry points
- API:
  - `GET /api/game/hero`
  - `POST /api/game/command` (SALVAGE_ITEM, CRAFT, ...)

---

## Market / Trading
**Purpose:** player-to-player bartering with atomicity
- UI: create offer, accept offer, list offers
- API:
  - `POST /api/game/command` (MARKET_CREATE, MARKET_ACCEPT, MARKET_CANCEL)
- Concepts: offer locking, atomic swap, idempotence, fees via ledger

---

## Alliance
**Purpose:** group play (roster + treasury + objectives)
- UI: create/join/leave; alliance status
- API:
  - `POST /api/game/command` (ALLIANCE_CREATE/JOIN/LEAVE, ...)
- Concepts: treasury through ledger, objectives contribute to season scoring

---

## DAO (optional)
**Purpose:** propose and vote on ruleset changes
- UI: proposals list, vote buttons
- API:
  - `POST /api/dao/propose`
  - `POST /api/dao/vote`
  - apply occurs by tick (DAO_APPLIED)
- Concepts: ruleset patches, guardrails

---

## Wallet (optional)
**Purpose:** display balance derived from ledger
- UI: wallet balance, recent transactions
- API:
  - `GET /api/wallet/balance`
- Concepts: projection from write-only ledger, epoch-namespaced dedupe

---

## Shop (optional, cosmetic-only)
**Purpose:** purchase cosmetics (not power)
- UI: shop catalog, purchase action, receipt
- API:
  - `POST /api/game/command` (SHOP_PURCHASE)
- Concepts: ledger receipt, report artifact, cosmetic-only enforcement
- API:
  - `POST /api/game/command` (SHOP_PURCHASE)
- Concepts: ledger receipt, report artifact, cosmetic-only guard

---

## Ops / Debug (DEV only)
- Surfaces are hidden unless dev mode.
- Any runtime errors in peripheral subsystems are recorded via ops error events.
