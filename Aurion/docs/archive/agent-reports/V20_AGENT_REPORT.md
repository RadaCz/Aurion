# V20 Agent Report — Synthetic Player Lab + Reward Panel Hook

Verdict: `SYNTHETIC_PLAYER_READY`

## Goal

Add a deterministic synthetic-player friction gate between API autoplayer proofs and human playtest. The gate must verify that the public game UI exposes a new-player path without mutating Core, game state, or runtime truth.

## Implemented

- Added `tools/synthetic_player_lab_v1.py`.
- Added `tests/test_synthetic_player_lab_v1.py`.
- Added `RUN_SYNTHETIC_PLAYER_LAB.cmd` and `.sh`.
- Added `docs/V20_SYNTHETIC_PLAYER_LAB.md`.
- Added `betaPlayerSetReward()` and `betaPlayerFirstGoalStarted()` in `clients/game_api/web_ui/ui/ui_core_impl.js`.
- Wired the first successful web guest session to show `#playerFirstRewardPanel`.
- Integrated `synthetic_player` into `tools/auto_closed_alpha_candidate_v1.py`.
- Updated status, manifest, and freeze manifest.

## Verified result

`tools.synthetic_player_lab_v1` now reports:

```text
SYNTHETIC_PLAYER_READY
engagement_proxy_score: 100/100
failed_steps: []
```

## Guardrails

- No Core rewrite.
- No `service.py` change.
- No `tick_runner.py` change.
- No daemon.
- No token, NFT, DAO treasury, monetization, or Web3 work.
- Synthetic lab does not claim the game is fun; it only reports friction proxies.

## Next

Run a real `/game/` private-window playtest, fill the manual playtest packet, then convert it to P0/P1/P2 backlog before any further feature work.
