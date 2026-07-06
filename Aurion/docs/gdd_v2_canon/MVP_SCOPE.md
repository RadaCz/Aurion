# GDD v2.0 Canon — MVP Scope (LOCKED)

## Win condition (season success)
A season is won when a player ends the season with the highest **reputation points**, computed deterministically from:
- total villages held
- total successful raids
- total net resources accumulated (capped contribution)

## Fail state (hard loss)
A player is eliminated if:
- they have **zero villages** for 48 ticks (2 in‑game days) continuously.

## Core loop (daily)
Per day (24 ticks):
1) Check village status (/status)
2) Spend resources on buildings (/build)
3) Queue troops (/train)
4) Decide one action (/attack or /defend posture later)
5) Read reports (/report)

## MVP features (must exist)
- Data-first world (JSON): world/players/villages + append-only commands/events
- Deterministic tick runner with audit + proof
- Village founding, resource ticks, build queue, train queue
- Attack travel event, battle resolve, report + loot + state updates
- Season length parameter (even if reset is manual initially)

## Explicit non-goals (not allowed in MVP)
See POST_MVP_BACKLOG.md (locked).
