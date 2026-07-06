# V25 Next Steps

## Recommended v26

`LOCAL_BROWSER_CONSOLE_CAPTURE_RUNBOOK`

Goal: make the manual browser-console pass repeatable without pretending that static gates replace a real browser.

Suggested scope:

1. run `/game/` locally or through ngrok,
2. capture console errors/warnings into a small manual artifact,
3. classify each item as P0/P1/P2,
4. patch only P0/P1,
5. keep synthetic/player gates green.

## Do not add yet

- token/NFT/DAO treasury,
- monetization,
- new combat/magic systems,
- new daemons,
- large `service.py` or `tick_runner.py` rewrites.
