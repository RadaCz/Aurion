# NOTE: This file is legacy. The authoritative MVP scope is in `docs/MVP.md`.

# Telegram MVP Flow (contract)

This document defines the **Telegram client contract** for Aurion Game MVP.
Telegram is a **text client** that writes validated commands into `commands.jsonl`
and reads status/reports from the workdir.

No UI logic lives in the game engine. Telegram is a wrapper.

## Identity mapping (single truth)

**Canonical rule:**

- `player_id = "tg_<telegram_user_id>"`

Example:

- Telegram user id `123456789` → `player_id = "tg_123456789"`

This rule MUST be used by:
- the Telegram bot wrapper
- any local tooling that simulates Telegram users

## Request id / idempotency (single truth)

All Telegram writes must be idempotent.

**Canonical rule for bot messages:**

- `client_request_id = "tgmsg_<chat_id>_<message_id>"`

Example:
- chat_id `-100777` and message_id `5421`
  → `client_request_id = "tgmsg_-100777_5421"`

If Telegram retries the same message delivery, the engine must treat it as duplicate:
- **duplicate** → NOOP
- return the **original stored result**

## Command mapping

Telegram commands map to game commands (writer) or read-only queries.

### /start

Goal: ensure the player exists. Optionally found initial village.

Recommended behavior:
1) ensure player exists (create if missing)
2) if player has no villages → write `FOUND_VILLAGE`

Write:
- `type = "FOUND_VILLAGE"`
- `payload = {"village_name": "<optional>"}`

Return (human-facing):
- created village id or "already registered"

Errors:
- `world_frozen`
- `invalid_command`

### /status

Read-only.
- does NOT write a command.

Reads:
- `world.json` (tick, frozen, season)
- `players.json` (player)
- `villages.json` (player villages)

Return:
- tick, resources, queues, troops, last reports summary

### /build <village_id> <building>

Example:
- `/build v1 hq`

Write:
- `type = "BUILD"`
- `payload = {"village_id":"v1","building":"hq"}`

Return:
- scheduled build event_id
- ETA ticks

Errors:
- `unknown_village`
- `not_owner`
- `invalid_building`
- `queue_full`
- `world_frozen`

### /train <village_id> <unit> <amount>

Example:
- `/train v1 militia 5`

Write:
- `type = "TRAIN"`
- `payload = {"village_id":"v1","unit":"militia","amount":5}`

Return:
- scheduled train event_id
- ETA ticks

Errors:
- `invalid_unit`
- `invalid_amount`
- `not_owner`
- `world_frozen`

### /send <from_village> <to_village> militia=<n>

Example:
- `/send v1 v2 militia=5`

Write:
- `type = "ATTACK"`
- `payload = {"from":"v1","to":"v2","militia":5}`

Return:
- scheduled battle event_id
- travel duration ticks

Errors:
- `unknown_target`
- `not_owner`
- `insufficient_troops`
- `world_frozen`

### /report [--list] [<report_file>]

Read-only by default.
- does NOT write a command.

Reads:
- `reports/` directory

Supported:
- list last N reports for player (filter by attacker_id or owned villages)
- show report file contents

Return:
- list: filenames + schema + tick
- show: JSON report body

## Where commands are written

Telegram wrapper must call the **command writer**:

- `game/client_writer.py`

Writer responsibilities:
- compute tick (must match current world tick)
- validate minimal required fields
- append canonical JSON line into `commands.jsonl`
- return machine-readable response (ok/fail + code)

Telegram responsibilities:
- parse user message
- map to writer input
- render human text from response



## Mini App (MVP-safe)
- Mini app uses Telegram WebApp `sendData()` to send JSON intents to the bot.
- Bot maps intents to commands via `game/client_writer.py`.
- Engine remains Telegram-agnostic.


## Replay (read-only)

Intent:
```json
{ "intent": "replay_show", "report_id": "battle_<id>.json" }
```
Or:
```json
{ "intent": "replay_show", "battle_id": "<id>" }
```

Text command:
- `/replay battle_<id>.json`
- `/replay <id>`
