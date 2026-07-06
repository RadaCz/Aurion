# V24 — First Screen + Reward Visibility Gate

Purpose: harden the exact public first-screen/reward path that was weak before Synthetic Player Lab v20.

The gate verifies:

- exactly one dominant `#btnStartGuest`,
- CTA appears before Developer tools,
- first-ten-minutes plan exists,
- reward panel DOM exists,
- `betaPlayerSetReward` exists,
- `betaPlayerFirstGoalStarted` is wired,
- next-step panel exists,
- last-action report panel exists,
- export proof panel exists,
- proof strip has reward/next surfaces,
- Reports UI renders `next_hint`.

Verdicts:

- `FIRST_SCREEN_REWARD_VISIBILITY_PASS`
- `FIRST_SCREEN_REWARD_VISIBILITY_NEEDS_P1_POLISH`
- `FIRST_SCREEN_REWARD_VISIBILITY_BLOCKED`

This is still a proof/polish layer, not a gameplay mechanic.
