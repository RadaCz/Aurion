# V16 — Report / Replay / Proof Discoverability Autoplayer

## Purpose

V16 extends the existing 30-minute progression proof with a player-facing evidence check.
The goal is not to add mechanics. The goal is to prove that after a longer deterministic
session the important results are discoverable as artifacts:

- latest action report,
- build start report,
- build finish report,
- travel started / arrived reports,
- export proof bundle,
- artifact index,
- replay payload,
- readable HTML evidence.

## Added tool

`tools/report_replay_discoverability_v1.py`

It runs `tools.progression_30min_autoplayer_v1` and then inspects the generated workdir and
reports surfaces. It writes:

- `reports/report_replay_discoverability/report_replay_discoverability_report.json`
- `reports/report_replay_discoverability/report_replay_discoverability_report.md`
- `reports/report_replay_discoverability/report_replay_discoverability_report.html`

## Verdicts

- `REPORT_REPLAY_DISCOVERABILITY_PASS`
- `REPORT_REPLAY_DISCOVERABILITY_NEEDS_UX_FIX`
- `REPORT_REPLAY_DISCOVERABILITY_FAIL`

## Score contract

The tool gives 10 points for each step:

1. progression proof passes,
2. latest action report is discoverable,
3. build start report is discoverable,
4. build finish report is discoverable,
5. travel report is discoverable,
6. export bundle is discoverable,
7. artifact index is discoverable,
8. replay artifact is discoverable,
9. HTML evidence is discoverable,
10. player route summary exists.

`REPORT_REPLAY_DISCOVERABILITY_PASS` requires score >= 90, proof surface score >= 90,
and no failed steps.

## Safety

- no new daemon,
- no token/NFT/DAO treasury/monetization,
- no Core rewrite,
- no direct Core state mutation,
- no external network,
- local in-process API only through the existing progression tool,
- writes only workdir and report artifacts.
