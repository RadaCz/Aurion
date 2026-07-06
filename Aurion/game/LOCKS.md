# Locks (Game line)

## Core = READ-ONLY
Aurion Core is locked. No new features.

Allowed changes:
- Bugfix only **when a test fails** or a real-use bug is confirmed.

## Studio = READ-ONLY
Aurion Studio is locked. No new features.

Allowed changes:
- Bugfix only **when a test fails** or a real-use bug is confirmed.

## Rule: Game never writes to the repo
Game runtime state must live in a **workdir** (outside the repo).
The repo contains code + docs only.

Baseline workdir template is provided in `game_work/` for convenience.
Copy it elsewhere for real runs.

## Single verification truth
- `pytest`
- `VERIFY_STUDIO.cmd` (Studio baseline)
- Game baseline:
  - `RUN_GAME_TICKER.cmd <workdir> 10` (dev) or `RUN_GAME_TICKER.cmd <workdir> 60` (prod)
