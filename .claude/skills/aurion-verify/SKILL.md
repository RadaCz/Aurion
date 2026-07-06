---
name: aurion-verify
description: Pick and run the right AURION test lane for a change, and correctly interpret failures — especially guard tests that encode past decisions. Use after any code change, before any commit, or when the user says "otestuj", "verify", "pusť testy", or a test/gate is red.
---

# AURION verify

~1100 test files, a gate pyramid, and Windows-fragile full runs. Running the wrong lane wastes 30+ minutes; misreading a guard failure causes damage. All commands run from inside `Aurion\`.

## Lane selection

| Situation | Command | Time |
|---|---|---|
| Iterating on one module | `python -m pytest tests/test_<area>*.py -q` or `-k <key>` | seconds–min |
| Any change, before commit (default) | `python -m tools.run_dev_tests_v1` | ~4 min |
| Engine/economy/combat behavior changed | targeted + golden: `python -m pytest -m golden -q` then dev lane | ~5 min |
| Before a merge/release-ish milestone | `python -m tools.release_candidate_gate_v1` | ~5 min |
| Deep loop / depth work | `python -m tools.depth_loop_gate_v1` and `python -m tools.depth_loop_causal_gate_v1` | min |
| Weekly / explicitly requested only | `python -m pytest -n auto -q --run-legacy --run-longrun --run-ops --run-ui` | long, fragile |

Never run the full monolith as a routine check. The dev lane (`run_dev_tests_v1`) is the canonical "am I safe" bar — it excludes legacy/longrun/ops by design.

**Determinism double-run rule:** any deterministic gate (`depth_loop_*`, `play_html_golden_loop_gate_v1`, golden baseline tools) must be run **twice** with outputs compared identical. One PASS is not a pass.

**Engine sanity without pytest:** `python -m tools.game_selfcheck` (uses a workdir *outside* the repo; if you see "Refusing to write inside repo root", your `--workdir` is wrong — never bypass with `--allow-repo-workdir`).

## Interpreting failures — the decision tree

For each failing test, classify before touching anything:

**A. Behavior test on code you changed** → your bug. Fix the code, not the test. If the behavior change is the *point* of your task, update the test's expectation and say so explicitly in the commit body.

**B. Guard test (forbidden pattern / contract / truth doc).** Names look like `test_ui_no_inline_onclick*`, `test_no_bare_except*`, `test_version_truth`, `test_docs_current_version`, `test_cmd_root_budget_v1`, `test_suite_tiers_v1`, `test_layer_separation_contract_v1`, `test_test_manifest_v1`, `test_ui_kingdoms_v1::test_sfx_disabled`, `*_contract_v1`. A red guard means **your change violates a recorded decision**. Read the test docstring/assertion to learn the decision, then change your code to comply. Known guards:
- inline `onclick=` banned in UI modules → use delegated listeners
- bare `except:` banned in `game/mvp/` → name the exception types
- `AudioContext`/SFX banned → audio is owner-gated off; don't re-enable
- task markers (TO-DO style) and standalone `...` banned in code and canonical docs → write the code or delete the note
- docs must not contradict `VERSION.txt`
- root-level file budget → don't add new root docs/cmds
- truth layers (`aurion_core/`, `game/`) must not import ops layers
- test hygiene: no `time.sleep`, no `urllib`, no duplicate helpers
- `root_cmd_exists(...)` / gate imports → sprawl files are load-bearing; restore the file you deleted
Deleting, skipping, or loosening a guard is **never** the fix. If the encoded decision itself seems wrong, stop and present the conflict to Radek.

**C. Test you didn't touch, failing before your change.** Confirm by checking whether it fails on the same file/area you edited: `git stash` is forbidden here, so instead read the failure and the file history (`git log --oneline -5 -- <path>`). If genuinely pre-existing: leave it red, record it in `.agents/fable/STATE.md` and your report. Don't blind-fix strangers' tests mid-slice.

**D. 403 `disabled_by_vertical_slice` in a contract/e2e test.** Not a bug — the surface is hidden by VS1 feature gates. Fix the *test setup*: `from tests._helpers.vs1 import ensure_vs1_contract_surfaces; ensure_vs1_contract_surfaces(str(workdir), "mafia")` (or `"dao"`, `"research"`, …).

**E. Windows environment failure**, not logic: `WinError 5` on state writes (zombie `serve_and_smoke` processes racing the workdir → `AURION.cmd stop`, kill strays, rerun), port already in use, stale `.git/index.lock`, CRLF whole-file diffs. Fix the environment, rerun, and only then judge the test.

## After tests pass

- Added/renamed test files → `python -m tools.tests_manifest` (dev lane reminds you; forgetting breaks `test_test_manifest_v1` later).
- New test files need: `test_<thing>_v1.py` naming, a marker from `pytest.ini` (`product`, `smoke`, `contract`, `gate`, `golden`, `determinism`, …), deterministic behavior.
- Report honestly: name the lane, the count, and any red left behind. "Dev lane green (651 tests), 1 pre-existing failure in test_X recorded in STATE.md" — never a bare "tests pass".
