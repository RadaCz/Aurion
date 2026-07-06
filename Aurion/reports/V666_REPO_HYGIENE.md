# Repo Hygiene — v666 Open Alpha Candidate

**Date:** 2026-06-25  
**Build:** v666 · **Verdict:** OPEN_ALPHA_PHASES_AUTOMATED_COMPLETE

## What this document covers

Complements `reports/releases/OPEN_ALPHA_PHASES_COMPLETE_V666.md` with repo hygiene, doc pointers, and verify commands after phases A→G (automated) and Phase B readiness (packet only).

## Phase status

| Phase | Automated | Human |
|-------|-----------|-------|
| A Release rebaseline | ✅ v663 | — |
| B Human playtest | 📋 readiness gate | ⏳ awaiting 5×15 min testers |
| C First session clarity | ✅ | — |
| D Second loop | ✅ SECOND_LOOP_READY | — |
| E Loot loop | ✅ LOOT_LOOP_READY | — |
| F GDD gap tests | ✅ | — |
| G Route extraction | ✅ | — |

## Doc map (canonical)

| Document | Purpose |
|----------|---------|
| `docs/START_HERE.md` | **Start here** — 5 commands |
| `docs/COMMANDS_HUMAN.md` | CMD tiers (ignore the other 190) |
| `docs/INDEX.md` | Unified `.md` + `.txt` index |
| `docs/COMMANDS.md` | Auto-generated script catalog |
| `VERSION.txt` | Current build (`v670`) |
| `AURION_VERSION_V670.txt` | Release metadata (current at root) |
| `versions/archive/` | Historical `AURION_VERSION_V*.txt` |
| `reports/releases/OPEN_ALPHA_PHASES_COMPLETE_V666.md` | Phase A→G summary (archived) |
| `reports/KNOWN_LIMITATIONS_ALPHA.md` | Alpha boundaries (portal sync) |
| `reports/playtests/HUMAN_PLAYTEST_5P_V666.md` | Phase B facilitator packet (v666) |
| `reports/playtests/HUMAN_PLAYTEST_15MIN_V669.md` | Current human playtest protocol |
| `PLAYER_CANONICAL_ENTRYPOINT.md` | `/play.html` truth |
| `KNOWN_ISSUES.md` | Open gaps + v666 phase pointer |

## Verify commands (local)

```powershell
Set-Location "d:\A.U.R.I.O.N\Aurion_601\AurionZ_v36\Aurion"
python -m pytest -n auto -q
python -m tools.phase_b_readiness_gate_v1
python -m tools.game_api_curl_smoke_contract_v1
python -m tools.game_selfcheck
python -m tools.play_html_golden_loop_gate_v1
python -m tools.release_candidate_gate_v1
python -m tools.deep_progression_autoplayer_v1 --steps 120
python -m tools.tests_manifest build_manifest
python scripts/freeze_manifest.py --write
```

Or: `AURION.cmd verify` (T0+T1 lanes) · `AURION.cmd play` (canonical player)

## Phase B (when testers exist)

1. `AURION.cmd play`
2. Fill `reports/manual_playtest_answers.json`
3. `python -m tools.human_playtest_triage_v1 --answers reports/manual_playtest_answers.json`
4. `python -m tools.human_playtest_backlog_v1`

Empty template → `HUMAN_PLAYTEST_TRIAGE_INCOMPLETE` (not a fake pass).

## Still owner-blocked

- Public HTTPS deploy + Stripe sandbox secrets
- Public smoke `--base <url>` in RC strict mode
- Phase B human fun/UX verdict

## Pointer from v663

Release rebaseline details: `reports/V663_RELEASE_REBASELINE.md` → superseded for day-to-day by this file and `reports/releases/OPEN_ALPHA_PHASES_COMPLETE_V666.md`.
