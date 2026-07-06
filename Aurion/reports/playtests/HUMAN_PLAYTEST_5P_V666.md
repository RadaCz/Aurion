# Human Playtest Packet — 5 testers × 15 min (Phase B)

**Build:** v666 · **Status:** READY FOR TESTERS (not yet executed)  
**Canonical client:** `aurion_web/play.html` via `AURION.cmd play`

## Instructions for facilitator

1. Launch: `AURION.cmd play` (or portal → Play).
2. Each tester gets a **fresh guest session** (no coaching beyond “play like a new player”).
3. Record 15 minutes per tester using the template below.
4. After all 5 sessions, run:
   ```powershell
   python -m tools.human_playtest_triage_v1 --answers reports/manual_playtest_answers.json
   python -m tools.human_playtest_backlog_v1
   ```
5. Fix **P0/P1 only** from triage; no new mechanics during playtest window.

## Per-tester checklist (15 min)

| Minute | Expected loop | Pass? | Notes |
|--------|---------------|-------|-------|
| 0–2 | Auto-start, see flow board + first goal | | |
| 2–5 | Build farm, claim first reward | | |
| 5–8 | Train troops, first scout/raid | | |
| 8–11 | Quest chain advances (tile/market hint) | | |
| 11–15 | Reports feed shows results; no silent reject | | |

## Questions (ask each tester)

1. Did you always know what to click next? (Y/N + quote)
2. Did combat feel fair on the first raid? (Y/N)
3. Did you find rewards/claims without help? (Y/N)
4. Any moment you felt stuck with no enabled action? (Y/N — **P0 if yes**)
5. Fun rating 1–5 (subjective; does not gate release)

## Answer template

Save filled answers to `reports/manual_playtest_answers.json` (see `tools/manual_playtest_packet_v1.py`).

## Verdict rules

- **HUMAN_PLAYTEST_PASS** — 0 P0, ≤2 P1 across 5 testers, all completed 15 min loop
- **HUMAN_PLAYTEST_NEEDS_POLISH** — P1 only, no P0
- **HUMAN_PLAYTEST_BLOCKED** — any P0 (freeze, no CTA, silent rejection, unplayable)

**This document does not claim human pass until filled answers exist.**
