# V13 — First Session Copy Polish

## Verdict

`FIRST_SESSION_COPY_POLISHED`

v13 turns the first-session feedback from internal command wording into player-facing text.
The raw command id still remains available in structured/debug fields such as `action_type`, but
it must not leak into `summary` or `next_hint`.

## What changed

- Added `clients/game_api/player_copy.py`.
- Added `tools/first_session_copy_audit_v1.py`.
- Added `tests/test_first_session_copy_polish_v1.py`.
- Added `RUN_FIRST_SESSION_COPY_AUDIT.cmd`.
- Updated first-session autoplayer copy warnings into a hard signal.
- Updated auto closed-alpha phase mode with `--phase copy_audit`.

## Player-copy contract

The first-session reports must say things like:

- `Farm construction started.`
- `Open the map and explore a nearby tile while your build queue runs.`
- `Your party started moving to the selected tile.`
- `Open Reports to review the travel result, then choose the next nearby tile to explore.`

They must not show raw player-facing text like:

- `VILLAGE_BUILD_START submitted`
- `TRAVEL_START submitted`
- `Open reports or continue advancing ticks.`

## Command examples

```powershell
python -m tools.first_session_autoplayer_v1 --report-dir reports\first_session_autoplay
python -m tools.first_session_copy_audit_v1 --report-dir reports\first_session_copy_audit
python -m tools.auto_closed_alpha_candidate_v1 --phase copy_audit
```

## Determinism and safety

- No daemon.
- No token / NFT / DAO treasury / monetization.
- No tick-runner rewrite.
- The player copy helper is pure and deterministic.
- The only game API behavior change is a small controlled last-action-report copy polish layer.
