# V12 Next Steps

## Current state

- V9 reconciled manifest/status drift after full-suite failures.
- V10 created deterministic tester packet export.
- V11 introduced API-level first-session autoplayer proof.
- V12 adds browserless UI first-session contract and HTML evidence reports.

## Recommended V13

**FIRST SESSION COPY POLISH**

Goal: make the first-session text feel like a game, not command/debug output.

Priority tasks:

1. Replace raw command summaries such as `VILLAGE_BUILD_START submitted` with player copy.
2. Keep raw command types in evidence/debug fields only.
3. Add a strict copy-quality gate for first-session `summary` and `next_hint`.
4. Ensure every rejected/disabled action has a short player-facing reason.
5. Add a regression ledger entry when copy falls back to raw command wording.

## Recommended V14

**30 MINUTE PROGRESSION AUTOPLAYER**

Goal: prove more than the first loop.

Candidate path:

- start,
- first build,
- map travel,
- report/replay,
- second suggested action,
- progress tick simulation,
- second build or research,
- dungeon/raid/scout candidate,
- final export proof.

No token, NFT, DAO treasury, real-money economy, new daemon, or Core rewrite should be added before these gates are stable.
