# AurionZ v11 — First Session Autoplayer Gate

## Mode

Forensic consolidation + player-facing gate hardening.

Runtime důkaz má přednost před plánem.

## What changed

v11 adds an automated new-player session simulator that treats Aurion as a game
surface, not as a list of isolated endpoints.

Added:

- `tools/first_session_autoplayer_v1.py`
- `tests/test_first_session_autoplayer_v1.py`
- `tools/auto_closed_alpha_candidate_v1.py`
- `tests/test_auto_closed_alpha_candidate_v1.py`
- `RUN_FIRST_SESSION_AUTOPLAYER.cmd`
- `RUN_AUTO_CLOSED_ALPHA.cmd`
- `docs/V11_FIRST_SESSION_AUTOPLAYER.md`
- `reports/first_session_autoplay/first_session_report.json`
- `reports/first_session_autoplay/first_session_report.md`
- `AURION_VERSION_V611.txt`

Updated:

- `AURION_STATUS.md`
- `tests/TEST_MANIFEST.json`

## First-session score

The autoplayer result in this build:

- verdict: `FIRST_SESSION_PLAYABLE`
- score: `100 / 100`
- failed steps: `[]`

The checked path is:

1. beta start works
2. village/profile visible
3. resources visible
4. suggested next action visible
5. first build command works
6. visible human feedback after build
7. map loads
8. map/travel action works
9. feedback report exists
10. next action/export proof exists after report

## Verification performed

```text
python -m pytest -q tests/test_first_session_autoplayer_v1.py tests/test_auto_closed_alpha_candidate_v1.py
7 passed

python -m pytest -q tests/test_first_session_autoplayer_v1.py tests/test_auto_closed_alpha_candidate_v1.py tests/test_aurion_status_is_current_v1.py tests/test_test_manifest_v1.py
10 passed

python -m pytest -q -m t0
76 passed, 1938 deselected, 1 warning

AURION_TEST_SUBPROCESS_TIMEOUT_SEC=10 python -m pytest -q -m "t1 and not slow_io and not longrun"
17 passed, 1997 deselected

python -m pytest -q tests/test_closed_alpha_gate_v1.py tests/test_opus_4_8_closed_alpha_complete_v1.py
17 passed

python -m compileall -q clients game tools aurion aurion_core studio scripts tests
PASS

python -m tools.first_session_autoplayer_v1 --report-dir reports/first_session_autoplay
FIRST_SESSION_PLAYABLE, score 100/100
```

The long wrapper `python -m tools.auto_closed_alpha_candidate_v1` was not used as
the sole proof in this sandbox because the single command exceeds the practical
interactive tool-call window here. Its constituent steps were run and verified
separately, and the wrapper is included for local Windows/operator runs.

## Protected-file check

No changes were made to the two risky monoliths:

- `clients/game_api/service.py`
- `game/mvp/tick_runner.py`

Their SHA-256 values match v10 exactly.

## Determinism and side effects

The new autoplayer is deterministic under a supplied workdir and seed:

- seed: `1`
- wall-clock truth mutation: none
- random: none
- external network: none
- direct Core state mutation: none
- writes: caller-supplied workdir and reports directory only

## Status

v11 is a safe closed-alpha automation patch. It does not add game mechanics,
monetization, DAO treasury, token/NFT features, runtime daemons, or Core rewrites.
