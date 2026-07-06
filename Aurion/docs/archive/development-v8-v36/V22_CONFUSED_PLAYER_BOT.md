# V22 — Confused Player Bot

Purpose: verify that a brand-new player can continue from the first `/game/` surface without knowing Aurion internals.

The bot is static/browserless and checks:

- one obvious player CTA,
- player-language label,
- Developer tools folded away,
- first ten minutes plan,
- reward surface,
- next-goal surface,
- report/proof/replay discoverability,
- no raw API/debug tokens on the primary surface.

Verdicts:

- `CONFUSED_PLAYER_CAN_CONTINUE`
- `CONFUSED_PLAYER_NEEDS_P1_POLISH`
- `CONFUSED_PLAYER_LOST`

It cannot prove fun. It only measures whether the first UI surface blocks a confused player.
