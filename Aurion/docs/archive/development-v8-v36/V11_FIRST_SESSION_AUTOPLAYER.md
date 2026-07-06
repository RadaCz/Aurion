# v11 — First Session Autoplayer Gate

## Purpose

v11 adds an automated player-shaped gate. The goal is not to prove that every
system exists. The goal is to prove that a new player can move through a first
session without a human operator explaining the game.

The autoplayer treats Aurion as a client-facing product:

1. Start a fresh beta session.
2. Verify village/profile visibility.
3. Verify resources and a suggested next action.
4. Start the first village build.
5. Verify human-readable feedback.
6. Open the map.
7. Inspect and travel to an adjacent tile.
8. Verify a new human-readable action report.
9. Export proof/evidence.
10. Confirm that the game tells the player what to do next.

## Command

```powershell
python -m tools.first_session_autoplayer_v1
```

Outputs:

- `reports/first_session_autoplay/first_session_report.json`
- `reports/first_session_autoplay/first_session_report.md`

## Score

- `90–100` → `FIRST_SESSION_PLAYABLE`
- `70–89` → `FIRST_SESSION_NEEDS_UX_FIX`
- `0–69` → `NOT_PLAYABLE_YET`

The score is deliberately product-facing. It rewards visible player progress,
not just HTTP 200 responses.

## Hard limits

This patch adds no token, NFT, DAO treasury, real-money economy, daemon, Core
rewrite, or game-state shortcut. The autoplayer uses the same local API surface
a tester would use.

## Optional operator gate

```powershell
python -m tools.auto_closed_alpha_candidate_v1
```

This runs the no-human-required proof chain: compileall, t0, t1 smoke,
closed-alpha gate, Opus gate, first-session autoplayer, manifest/status checks,
and protected-file growth guard for `service.py` and `tick_runner.py`.
