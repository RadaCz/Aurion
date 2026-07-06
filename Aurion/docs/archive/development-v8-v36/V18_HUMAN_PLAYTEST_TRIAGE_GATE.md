# V18 — Human Playtest Triage Gate

## Purpose

v18 turns the manual playtest packet into a deterministic triage workflow. Automated players already prove reachability. The next missing evidence is human clarity: whether the player understands the first screen, the first click, the result, the next goal, and the report/replay/proof path.

This is not a fake human pass. A blank packet is classified as `HUMAN_PLAYTEST_TRIAGE_INCOMPLETE`.

## Added

- `tools/human_playtest_triage_v1.py`
- `tests/test_human_playtest_triage_v1.py`
- `RUN_HUMAN_PLAYTEST_TRIAGE.cmd`
- `manual_playtest_answers_template.json` generation from `tools/manual_playtest_packet_v1.py`
- `reports/human_playtest_triage/*`

## Operator flow

1. Generate or open the packet:

   ```powershell
   python -m tools.manual_playtest_packet_v1 --report-dir reports/manual_playtest_packet
   ```

2. Fill:

   ```text
   reports/manual_playtest_packet/manual_playtest_answers_template.json
   ```

3. Run triage:

   ```powershell
   RUN_HUMAN_PLAYTEST_TRIAGE.cmd reports\manual_playtest_packet\manual_playtest_answers_template.json
   ```

4. Read:

   ```text
   reports/human_playtest_triage/human_playtest_triage_latest.md
   ```

## Verdicts

- `HUMAN_PLAYTEST_TRIAGE_INCOMPLETE`: required human answers are missing.
- `HUMAN_PLAYTEST_TRIAGE_P0_BLOCKED`: a blocker prevents play, report/proof visibility, or next-step clarity.
- `HUMAN_PLAYTEST_TRIAGE_P1_FIX_REQUIRED`: playable but confusing or weak enough to require polish before the next feature patch.
- `HUMAN_PLAYTEST_TRIAGE_CLEAR`: filled packet has no P0/P1 blockers.

## Determinism

The triage tool is deterministic for a given input file. It does not start a server, does not use the network, does not mutate game state, and writes only report artifacts.

## Forbidden in this patch

- no token/NFT/DAO treasury
- no monetization
- no new daemon
- no Core rewrite
- no `service.py` growth
- no `tick_runner.py` growth
