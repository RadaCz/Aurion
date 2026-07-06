# V26 Next Steps

Recommended v27: `HUMAN_FIRST_SCREEN_PLAYTEST_CAPTURE`.

Do not add new mechanics before the first manual player-stage pass.

## Run order

1. Run local truth:
   - `RUN_LOCAL_ONLINE_TRUTH.cmd`
2. Open `/game/` in a private browser window.
3. Click through:
   - Start / Village / Map / Quests / Reports / More
4. Write human notes into:
   - `reports/manual_playtest_packet/manual_playtest_answers_template.json`
5. Run:
   - `RUN_HUMAN_PLAYTEST_TRIAGE.cmd reports\manual_playtest_packet\manual_playtest_answers_template.json`
   - `RUN_HUMAN_PLAYTEST_BACKLOG.cmd reports\human_playtest_triage\human_playtest_triage.json`
6. v27 should fix only real P0/P1 issues from that human pass.

## Do not do in v27

- token
- NFT
- DAO treasury
- payment
- new combat
- new Guardian
- n8n
- big service.py rewrite
- tick_runner.py rewrite
- new daemon

The next useful truth is whether a human can understand one scene at a time, not whether we can add another system.
