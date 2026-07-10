# Aurion Open Beta – How to Play (v168)

> **Historický návod (v168, mini-app éra, port 8088).** Dnes: `AURION.cmd play` → http://127.0.0.1:8080/play.html — viz [../../PLAYTEST.md](../../PLAYTEST.md).

⚠ **Beta world** – progress will be wiped. This is a test world.

## Goal (what you can do right now)

Within ~60 seconds you should be able to:

1. Start a new player (one click)
2. See your village + resources
3. See the map (fog-of-war around your spawn)
4. Build a farm
5. Train militia
6. Attack a nearby NPC camp
7. Open the combat report (and replay if present)

## Fast start (Web UI)

1. Run the beta stack (Windows):

- `RUN_MINI_APP.cmd`

2. Open the UI:

- http://127.0.0.1:8088/

3. API root (for diagnostics):

- http://127.0.0.1:8098/

4. Click in UI:

- **Start (Beta World)**

5. Optional (demo/QA):

- **Demo: New Player (60s)** (queues Build → Train → Attack)

## Notes / constraints

- Deterministic tick-based simulation (no runtime RNG for gameplay).
- Ticker applies queued commands on ticks (see `RUN_GAME_TICKER.cmd` for interval).
- Open beta is shared by everyone using the same `GAME_WORKDIR`.

## Verification (Windows PowerShell)

This project does not use `requirements.txt`. The canonical entrypoint is `RUN.cmd`.

1. Verify GAME gate:

- `RUN.cmd VERIFY_GAME`

2. Start API + UI:

- `RUN_MINI_APP.cmd`

3. Minimal health checks:

- `curl.exe -s http://127.0.0.1:8098/api/health`
- `curl.exe -s http://127.0.0.1:8098/api/game/health`

4. E2E smoke (API queue + ticks + expedition resolved):

- `powershell -NoProfile -ExecutionPolicy Bypass -File tools\smoke_game_e2e.ps1 -BaseUrl http://127.0.0.1:8098 -PlayerId alice`

## Known limitations (expected in Public Alpha)

- No real accounts/passwords yet (guest ids).
- Limited unit types (militia/archer).
- NPC is a minimal “NPC camp” (engine creates a deterministic opponent village).
- UI is functional, not polished.

## Reset (wipe)

To wipe the beta world workdir:

- `RESET_WORLD.cmd "<workdir>"`

Example:

- `RESET_WORLD.cmd "%TEMP%\aurion_game_work"`

## Open Beta playbook

See: OPEN_BETA_PLAYBOOK.md
