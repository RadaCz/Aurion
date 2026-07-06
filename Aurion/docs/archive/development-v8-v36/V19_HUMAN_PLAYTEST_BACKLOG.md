# V19 — Human Playtest Backlog Gate

Purpose: convert a filled `human_playtest_triage_v1` report into a deterministic implementation backlog.

v18 can say whether a human playtest packet is incomplete, P0-blocked, P1-polish-required, or clear. v19 adds the next safe layer: turn that verdict into concrete P0/P1/P2 work items with acceptance criteria.

This is intentionally fail-closed for human evidence:

- blank human answers do not become a pass;
- missing answers produce `HUMAN_PLAYTEST_BACKLOG_WAITING_FOR_INPUT`;
- P0 issues produce `HUMAN_PLAYTEST_BACKLOG_P0_READY` and block feature work;
- P1 issues produce `HUMAN_PLAYTEST_BACKLOG_P1_READY` and require polish before features;
- P2-only issues produce `HUMAN_PLAYTEST_BACKLOG_CLEAR_FOR_NEXT_ALPHA_STEP`.

## Commands

```powershell
RUN_MANUAL_PLAYTEST_PACKET.cmd
RUN_HUMAN_PLAYTEST_TRIAGE.cmd reports\manual_playtest_packet\manual_playtest_answers_template.json
RUN_HUMAN_PLAYTEST_BACKLOG.cmd reports\human_playtest_triage\human_playtest_triage.json
```

## Outputs

- `reports/human_playtest_backlog/human_playtest_backlog.json`
- `reports/human_playtest_backlog/human_playtest_backlog.md`
- `reports/human_playtest_backlog/human_playtest_backlog.html`
- `reports/human_playtest_backlog/human_playtest_backlog_latest.md`

## Non-goals

No gameplay mechanics, no daemon, no Core rewrite, no token/NFT/DAO treasury/monetization, and no service.py/tick_runner.py growth.
