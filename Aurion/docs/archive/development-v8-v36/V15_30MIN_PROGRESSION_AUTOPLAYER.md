# V15 — 30-minute Progression Autoplayer

## Purpose

V15 extends the automated player proof from a first/second loop into a deterministic longer-session progression proof. It does not wait for wall-clock time. It advances the existing tick engine through bounded `run_tick` calls and interacts with the public Game API as a client.

## Contract

Inputs:

- clean workdir,
- existing `game/contracts/game_contract_v0.json`,
- local in-process Game API server,
- seed `1`.

Outputs:

- `reports/progression_30min_autoplay/progression_30min_report.json`,
- `reports/progression_30min_autoplay/progression_30min_report.md`,
- `reports/progression_30min_autoplay/progression_30min_report.html`,
- verdict: `PROGRESSION_30MIN_PLAYABLE`, `PROGRESSION_30MIN_NEEDS_UX_FIX`, or `PROGRESSION_30MIN_NOT_PLAYABLE`.

## Measured surfaces

- progression score,
- economy score,
- decision score,
- copy score,
- proof score.

## Invariants

- The tool never edits Core or game source.
- The tool never mutates state except through the existing tick runner and public Game API commands.
- No external network is used.
- No wall-clock time is used as game truth.
- No daemon or background service is introduced.
- `tick_runner.py` remains unchanged.

## Why this matters

V11 proved the first API session. V12 proved the UI surface exists. V13 polished player-facing copy. V14 proved a second loop. V15 proves that a longer deterministic progression path has build feedback, tick progression, completion/progress evidence, map travel, a second build, economy pressure, copy quality, and proof export.
