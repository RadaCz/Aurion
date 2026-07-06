# V18 Next Steps

## Current status

v18 adds the human playtest triage gate. The project now has:

- first-session API autoplayer
- UI first-session contract
- copy polish audit
- second-loop autoplayer
- 30-minute progression autoplayer
- report/replay/proof discoverability
- report journal UI contract
- manual playtest packet
- human playtest triage gate

## What should happen next

Do not add new mechanics yet. The next valuable evidence is a filled human playtest packet from a clean `/game/` run.

Recommended flow:

1. Start local game.
2. Expose through ngrok only if needed.
3. Open `/game/` in a clean browser session.
4. Play 10–30 minutes.
5. Fill `reports/manual_playtest_packet/manual_playtest_answers_template.json`.
6. Run `RUN_HUMAN_PLAYTEST_TRIAGE.cmd`.
7. Fix only P0/P1 issues.

## Recommended v19

`FIRST_10_MINUTES_POLISH_FROM_HUMAN_TRIAGE`

Only implement this after a filled human packet exists.

Allowed work:

- make next action more visually dominant
- clarify reward feedback
- improve report/replay/proof wording
- reduce visual/debug clutter
- tighten first-screen decision hierarchy

Still forbidden:

- token/NFT/DAO treasury/monetization
- new Guardian/daemon
- large backend feature sprint
- `service.py` or `tick_runner.py` rewrite
