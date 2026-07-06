# V14 — Dynamic Copy + Second Loop Autoplayer

## Purpose

v13 proved that the first session uses player-facing copy instead of raw command tokens. v14 removes the remaining first-session copy debt: build feedback is no longer hardcoded to Farm.

v14 also adds a second-loop autoplayer to prove that the game does not stop at a single scripted tutorial action. The robot completes a first build, performs a map/travel action, receives report feedback, then submits a second village build and checks that a follow-up decision still exists.

## Added

- `tools/second_loop_autoplayer_v1.py`
- `tests/test_second_loop_autoplayer_v1.py`
- `RUN_SECOND_LOOP_AUTOPLAYER.cmd`
- `reports/second_loop_autoplay/second_loop_report.json`
- `reports/second_loop_autoplay/second_loop_report.md`
- `reports/second_loop_autoplay/second_loop_report.html`

## Changed

- `clients/game_api/player_copy.py`
  - `VILLAGE_BUILD_START` now derives copy from command payload or state delta.
  - Examples:
    - `farm` -> `Farm construction started.`
    - `warehouse` -> `Storage upgrade started.`
    - `barracks` -> `Barracks construction started.`
    - missing building -> `Construction started.`

- `clients/game_api/service.py`
  - passes the validated command payload into the pure player-copy helper.

- `tools/auto_closed_alpha_candidate_v1.py`
  - added `second_loop` phase.

## Verdicts

Second-loop score:

- `90–100` -> `SECOND_LOOP_PLAYABLE`
- `70–89` -> `SECOND_LOOP_NEEDS_UX_FIX`
- `0–69` -> `SECOND_LOOP_NOT_PLAYABLE_YET`

Decision score measures whether the run exposes:

- next action
- reason field
- resource pressure/economy visibility
- map option
- report result
- follow-up choice

## Safety

No token, NFT, DAO treasury, monetization, daemon, Core rewrite, or `tick_runner.py` change was introduced.
