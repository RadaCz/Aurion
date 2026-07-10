# Aurion — Test strategy (v2)

> **Problem:** 1000+ test files (full suite ~3506 tests as of 2026-07-09) — mostly valuable, but default run was ~20 min of mixed legacy + product + ops.  
> **Fix:** Tiered lanes with **skip-by-default** for legacy, longrun, ops, browser.

## Commands

| When | Command | ~Time |
|------|---------|-------|
| **Daily dev** | `python -m tools.run_dev_tests_v1` | 3–8 min |
| **Default pytest** | `python -m pytest -q` | ~5–12 min (legacy/longrun/ops/browser skipped) |
| **Pre-merge** | `python -m tools.release_candidate_gate_v1` | ~5 min |
| **Full monolith** | `python -m pytest -n auto -q --run-legacy --run-longrun --run-ops --run-ui` | ~20 min |
| **Weekly / release** | Full monolith + manual playtest | |

## What runs by default

**Included:** core game truth, API routes, player_flow, canonical `aurion_web` play tests (non-browser), studio pipeline, hygiene guards.

**Skipped unless flagged:**
- `--run-legacy` — `web_ui` monolith, `ui_v26+` StageShell/SceneDirector twins (~25 files)
- `--run-longrun` — autoplayers 15–60 min, soak tests
- `--run-ops` — oracle, scoreboard, roadmap seeders (~41 files)
- `--run-ui` — `*browser*` Playwright tests

## What we deleted / merged

- `test_docs_truth_v644.py` + `test_docs_truth_v656.py` → **`test_docs_truth_milestones_v1.py`**

## What we did NOT delete (yet)

Legacy files remain in repo for forensic reference but **do not run** in default lane. Phase B2: move to `tests/archive/legacy/` when stable.

## Agent rule

**Never** run full `-n auto` after UI tweaks. Use `run_dev_tests_v1` or targeted paths.
