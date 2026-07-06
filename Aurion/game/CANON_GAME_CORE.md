# CANON GAME CORE (CONSTITUTION)

The game is a sequence of discrete ticks in which players submit decisions,
the engine applies them deterministically to the world state,
and the outcome is always auditable and verifiable.

## What is a Player
- Identifier: `player_id` (canonical for Telegram: `tg_<telegram_user_id>`)
- Owns: zero or more Villages (MVP: at most one)
- Writes: Commands (append-only)
- Never edits state files directly

## What is a Village
- Identifier: `village_id`
- Owner: `owner_id = player_id`
- State: resources, buildings, queues, troops
- Invariants:
  - no negative resources
  - no negative troop counts
  - queues are processed only by Tick

## What is a Tick
- One deterministic step of time.
- Consumes due Commands and due Events.
- Produces updated state, reports, and proof/audit artifacts.
- Real-time timing is only scheduler concern.

## What is a Command
- A player decision written to `commands.jsonl` (append-only).
- Must include: schema, id, tick, player_id, type, payload (payload may be empty for FOUND_VILLAGE)
- Optional: `client_request_id` for idempotency.

## What is an Illegal Command
- Violates schema/type/payload contract, ordering, ownership, or invariants.
- Must not mutate state.
- Returns machine-readable error codes.

## What is Deterministic Outcome
Determinism holds for:
- tick transitions
- command -> outcome
- economy
- combat resolution (seeded by stable identifiers)

Determinism does NOT apply to:
- UI timing
- notification delivery time
- animations
- flavor text

## Hard Limits (LOCKED)
These are *engine-enforced* rules. If any are violated, the run must fail.

### Tick boundary
- **No state change outside Tick.**
- Commands and Events are **append-only** inputs; they never directly mutate world state.
- Only the Tick Runner may write to: `world.json`, `players.json`, `villages.json`, `leaderboard.json`, `reports/*`, `replays/*`.

### RNG policy
- **No RNG without a seed.**
- If randomness is introduced later, it must be derived from stable identifiers (e.g. `sha256(world_seed|battle_id)`), never wall-clock.

### Combat + replay policy
- **No battle without a replay.** Every `BATTLE_RESOLVE` must emit:
  - a `battle_report_v0` in `reports/`
  - a `battle_replay_v0` in `replays/`
  - the report must reference the replay path + sha256.

### Frozen world policy
- When `world.frozen == true`, the engine must refuse to advance ticks or accept state-changing commands.

## MVP Feature Freeze
- **Combat MVP is locked.** No new units, no gear, no magic, no effects.
- **Game MVP commands are locked.** No new commands without a new version bump and tests.
## Gameplay Scope (where loops are defined)
MVP player-facing gameplay loops and scope are defined in `docs/MVP.md`.
This CANON governs invariants and hard limits; MVP governs experience.


## Forbidden in MVP runtime
- No rifts / mafia / gear rarity / DAO.
- Legacy archives are concept reference only, never code.
