# v11 Next Steps

## Current state

Aurion now has a full-green base from v10 and a v11 first-session autoplayer that
scores the automated new-player path as `FIRST_SESSION_PLAYABLE` with `100/100`.

This means the next phase should not be another backend feature burst. The next
phase should be player comprehension and evidence quality.

## Recommended v12

**v12 — First Session UX Evidence Pack**

Goal: turn first-session results into a better operator/tester decision surface.

Recommended work:

1. Add a compact first-session HTML report for non-technical review.
2. Add screenshot checklist placeholders without requiring Playwright.
3. Add report/replay discoverability proof: after an action, the UI must surface
   where the player can find the report.
4. Add next-action copy audit: every first-session action must have short,
   player-grade wording.
5. Add a regression ledger entry when the autoplayer score drops below 100.

## Still not recommended

Do not start token/NFT/DAO treasury/real-money/premium work yet. Do not rewrite
`service.py` or `tick_runner.py`. Do not add background daemons to make the first
session look alive. The player path should remain API-verified and deterministic.

## Later sequence

1. v12: first-session evidence pack / HTML operator report.
2. v13: UI discoverability and report/replay handoff hardening.
3. v14: disabled-button reason audit over web + Telegram parity.
4. v15: narrow strangler extraction plan for new handlers only, with no monolith
   growth allowed.
