# Aurion Game — MVP Core Baseline (Legacy Canon)

> ⚠️ **STATUS: MVP CORE BASELINE / LEGACY CANON**  
> This is not the current player-product scope.  
> For current work use:
> - `docs/product/PRODUCT_TRUTH.md`
> - `docs/product/CURRENT_SCOPE.md`
> - `docs/product/TRAVIAN_CORE_FEEL_GATE.md`
>
> This file remains useful for the minimal deterministic engine baseline:
> **FOUND_VILLAGE → BUILD → TRAIN → ATTACK → REPORT.**

> **Label:** CANON gameplay baseline · some UI/Studio counts superseded by [product/CURRENT_SCOPE.md](product/CURRENT_SCOPE.md) and [STATUS.md](STATUS.md).

This document defines the **MVP Core Baseline** only.
CANON (`CANON_GAME_CORE.md`) defines invariants and hard limits; MVP defines player-facing loops.

## 0) MVP Non-Goals (explicitly out)
- No alliances, mafia, magic, gear rarity, DAO (CANON: forbidden in MVP runtime).
- No real-time PvP. All PvP is async resolve + report.
- No multiple villages per player (MVP: at most one).

## 1) World Model (MVP)
- One seasonal world, reset at season end.
- One map.
- One race / one village type (MVP simplification).
- World truth advances only on ticks.

## 2) Time & Tick Model
- UI can be realtime.
- **State changes only in Tick** (CANON tick boundary).
- Default tick interval:
  - Dev: 10s
  - Prod: 60s
- Each tick processes:
  - due commands (append-only)
  - due events
  - production + caps
  - queue progress (build/training)

## 3) MVP Entities
### Player
- `player_id` (Telegram canonical: `tg_<telegram_user_id>`)
- owns: max 1 village
- writes: commands only (never edits state files directly)

### Village
- `village_id`, `owner_id`
- resources (wood/clay/iron) + caps
- buildings + queues
- troops

## 4) MVP Buildings (5)
1. HQ (unlock gate)
2. Lumber Mill (wood production)
3. Clay Pit (clay production)
4. Iron Mine (iron production)
5. Barracks (train troops)

Rules:
- build has: cost + build_time + effect
- queues are processed only by tick
- no negative resources

## 5) MVP Units (1)
- Militia
Rules:
- training consumes resources + time
- no negative troop counts

## 6) MVP Commands (gameplay)
Canonical gameplay commands (locked; new commands require version bump + tests):
- FOUND_VILLAGE (onboarding)
- BUILD
- TRAIN
- ATTACK

Read-only:
- STATUS
- REPORTS

Rules:
- commands are append-only inputs
- illegal commands never mutate state (must return machine-readable error)

## 7) MVP Gameplay Loop (what player does)
1) Start / register → FOUND_VILLAGE
2) Tick produces resources (with caps)
3) Player spends resources:
   - BUILD (upgrade village)
   - TRAIN (produce militia)
4) Player may ATTACK another village (async)
5) Player reads REPORTS (battle reports / replays)

## 8) PvP MVP (async only)
- Attack submits ATTACK command.
- Resolution occurs in tick.
- Every battle must emit:
  - battle_report_v0 (reports/)
  - battle_replay_v0 (replays/)
  - report references replay path + sha256 (CANON replay policy).

## 9) Telegram / MiniApp MVP contract
Telegram is a wrapper; game logic is in engine.
- initData required only when `AURION_REQUIRE_TG_INITDATA=1`
- MiniApp intents are mapped to commands:
  - start → FOUND_VILLAGE
  - build → BUILD
  - train → TRAIN
  - attack → ATTACK
  - status/reports → read-only queries

## 10) Definition of Done (MVP)
MVP is done when:
- A player can complete the loop:
  FOUND_VILLAGE → BUILD/TRAIN → ATTACK → REPORTS
- determinism holds (same inputs → same outputs)
- verify gates stay green (VERIFY_GAME + VERIFY_BETA)
