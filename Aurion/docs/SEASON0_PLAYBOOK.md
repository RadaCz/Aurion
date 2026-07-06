# Season0 playbook (1 page)

## Definition
- Start tick: 0
- End tick: season_length_ticks (default: 3000)
- Reward policy: see `game/mvp/season_rewards_v1.py` (ledger-written, deterministic)
- Guardian mode:
  - warn: ops only
  - freeze: creates `ops/freeze_reason.json` + `ops/freeze_tick.txt`

## Export artifacts
On season end (or `END_SEASON0.cmd`), produce:
- `workdir/out/season_summary.json`
- `workdir/out/leaderboard.json`
- `workdir/out/dominance_metrics.json`
- `workdir/out/season_bundle_manifest.json`
- `workdir/out/proof_bundle.zip`

## Scripts
- Start: `START_SEASON0.cmd` (resets + initializes workdir)
- End: `END_SEASON0.cmd` (freeze + export)

## Rollback
- Rollback = delete the workdir directory and rerun `START_SEASON0.cmd`.
- For reproducible reruns: keep seed + season_length_ticks identical.
