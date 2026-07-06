# V13 Next Steps

## Current state

v13 establishes that the first-session path is not only playable through API/UI contracts, but also uses player-facing copy for the first build and map/travel feedback.

## Recommended v14

`30_MIN_PROGRESSION_AUTOPLAYER`

Goal: extend the robot from a first-session loop into a longer deterministic play loop.

Suggested proof path:

1. Start game.
2. Execute first build.
3. Advance enough ticks to observe progress.
4. Open map.
5. Travel/explore a nearby tile.
6. Execute a second meaningful action: build/research/scout/raid depending on available state.
7. Verify reports/replay/export proof.
8. Score 0-100 with verdicts:
   - `PROGRESSION_30MIN_PLAYABLE`
   - `PROGRESSION_30MIN_NEEDS_UX_FIX`
   - `PROGRESSION_30MIN_BLOCKED`

## Do not do yet

- No monetization.
- No token/NFT.
- No DAO treasury.
- No new background daemon.
- No broad rewrite of `service.py` or `tick_runner.py`.
