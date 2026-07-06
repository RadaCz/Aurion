# V20 Next Steps — Synthetic Player to Human Playtest

V20 closes the missing bridge between automated API/UI proofs and the manual playtest packet.

Current verified state:

- Synthetic Player Lab: `SYNTHETIC_PLAYER_READY`, score `100/100`.
- First reward panel hook is wired through `betaPlayerSetReward()` and `betaPlayerFirstGoalStarted()`.
- The primary player surface exposes CTA, first-ten-minute plan, reward/next step, report/replay/proof, and folded developer tools.
- `service.py` and `tick_runner.py` remain unchanged from v19.

Recommended v21:

1. Run tunnel truth with a fresh ngrok URL.
2. Open `/game/` in a private browser window.
3. Play 10–30 minutes manually.
4. Fill `reports/manual_playtest_packet/manual_playtest_answers_template.json`.
5. Run human triage and backlog.
6. Patch only P0/P1 findings from real human evidence.

Do not add token, NFT, DAO treasury, monetization, new daemons, large mechanics, or Core rewrites before the first honest manual playtest is triaged.
