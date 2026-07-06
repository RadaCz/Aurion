# Aurion Human Playtest Backlog v1

Verdict: `HUMAN_PLAYTEST_BACKLOG_WAITING_FOR_INPUT`
Implementation mode: `WAIT_FOR_FILLED_MANUAL_PACKET`
Ready for feature work: `False`

## Next actions

- Run `/game/` in a clean browser through local/ngrok as a human player.
- Fill reports/manual_playtest_packet/manual_playtest_answers_template.json or manual_playtest_notes.md.
- Run RUN_HUMAN_PLAYTEST_TRIAGE.cmd against the filled answers.
- Run this backlog tool again and fix only P0/P1 items first.

## Backlog

- none

## Guardrails

- No token, NFT, DAO treasury, monetization, daemon, or Core truth-state rewrite.
- Do not grow service.py or tick_runner.py unless the patch explicitly proves necessity.
- Runtime/test/log evidence has priority over roadmap text.
- Human clarity issues must be traced to P0/P1/P2, not hidden in generic notes.

## Missing human answers

- first_thing_seen
- first_click
- understood_after_click
- next_goal_visible
- reward_signal
- confusing_moment
- lost_motivation
- wanted_next
- report_replay_found
- one_sentence_verdict
