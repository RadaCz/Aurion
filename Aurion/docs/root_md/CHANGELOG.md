# Changelog

## V98 (FÁZE 0-8: ZÁKLADNA A JEDEN PRAVDIVÝ START)

### Added
- **Phase 0**: Unified entrypoints (`RUN.cmd`, `VERIFY.cmd`, `VERIFY_GAME.cmd`, `VERIFY_BLACKOUT.cmd`, `BLACKOUT.cmd`, `STUDIO_BUILD_DELIVER.cmd`)
- **Phase 1**: Gold baseline tools (`tools/repo_manifest.py`, `tools/gold_snapshot.py`)
- **Phase 2**: Core lock verification (`tests/test_core_lock.py` extended, `tools/phase2_core_lock_verify.py`)
- **Phase 3**: Studio lock verification (`tools/phase3_studio_lock_verify.py`) - fail-closed intake validation
- **Phase 4**: Demo E2E flow (`tools/phase4_demo_e2e.py`) - full REGISTER → BUILD → TRAIN → ATTACK → report flow
- **Phase 5**: Blackout runner with metrics gates (`tools/phase5_blackout_runner.py`)
- **Phase 6**: Season rollover + reports (`tools/phase6_season_rollover.py`)
- **Phase 7**: Moderation audit flow (`tools/phase7_moderation_audit.py`) - deterministic sorted dict keys
- **Phase 8**: One-button verify/build/freeze (`tools/phase8_one_button.py`, `ONE_BUTTON.cmd`) - actual freeze implementation
- `scripts/windows/CLEAN_PORTS.cmd`: Cleanup tool for ports and Python processes
- `VERIFY.cmd` now includes API smoke test (health + frozen state check)

### Changed
- `RUN.cmd` defaults to `play` mode
- `VERIFY.cmd` defaults to `pr` mode and includes API smoke
- `tools/api_smoke_test.py` now checks `frozen=false` in `/api/game/health`
- `tools/gold_snapshot.py`: Requires `--snapshot-id` or uses git hash (deterministic, no wall-clock)
- `tools/phase8_one_button.py`: Implements actual freeze (sets `frozen=true` in `world.json`)
- `tools/phase7_moderation_audit.py`: Uses `sorted(offers.keys())` for deterministic selection
- `tools/phase3_studio_lock_verify.py`: Fail-closed (no fallback manual order creation)
- `tools/phase4_demo_e2e.py`: Full demo flow with REGISTER, BUILD, TRAIN, ATTACK, report verification

### Fixed
- **INV-FREEZE-001**: Freeze now actually sets `frozen=true` in `world.json` (not placeholder)
- **INV-DET-001**: Gold snapshot uses git hash or requires explicit `--snapshot-id` (no wall-clock)
- **INV-DET-002**: Moderation audit uses `sorted()` for deterministic dict key selection
- **INV-POLICY-001**: Phase 3 intake validation is fail-closed (no bypass via manual JSON)

### Verification
- `.\VERIFY.cmd`
- `.\ONE_BUTTON.cmd --gold`
- `python tools/phase4_demo_e2e.py --workdir test_demo`

## V71

### Added
- `clients/telegram_mini_app/static/ui_actions.js`: stable UI action facade (`window.UI`) for deterministic wiring and back-compat.

### Fixed
- `clients/telegram_mini_app/static/index.html`: removed stray JavaScript after `</html>` and moved `window.replayFromLoadedReport` export into the main script block.
- `clients/telegram_mini_app/static/index.html`: included `ui_actions.js` so the facade is available at runtime.

### Verification
- `python -m compileall -q .`
- `pytest -q tests/test_ui_click_surface_contract.py tests/test_ui_onclick_handlers_global.py tests/test_ui_report_autoloads_replay.py tests/test_rubric_coverage_selfcheck.py`

## V72

### Added
- `AURION_BUILD_V72.txt`: build marker.
- `tests/test_long_run_sim_writes_report.py`: ensures long-run sim persists a canonical report for nightly gates.

### Changed
- `tools/long_run_sim.py`: now writes `reports/long_run_sim.json` (canonical JSON) into the workdir.
- `verify.py` nightly: enforces **hard budgets** by parsing produced reports:
  - blackout smoke: status must be `ok`, `ticks_per_second` >= 2.0, `rejected_ratio` <= 0.70
  - balance smoke: status must be `ok`, `ticks_per_second` >= 1.0, `rejected_ratio` <= 0.80
  - long_run_sim: `ok` must be true and report must exist

### Tests
- Extended `tests/test_rubric_coverage_selfcheck.py` to require budget enforcement strings in `verify.py`.

### Verification
- `python -m compileall -q .`
- `pytest -q tests/test_rubric_coverage_selfcheck.py tests/test_long_run_sim_writes_report.py`

## V73

### Added
- `tools/chaos_suite.py`: deterministic chaos/fault-injection gate (freeze->reject) with determinism check.
- `AURION_BUILD_V73.txt`: build marker.
- `tests/test_chaos_suite_smoke.py`: verifies the chaos suite runs and returns exit 0.

### Changed
- `verify.py` nightly: runs `tools.chaos_suite` as an additional hard gate.
- `tests/test_rubric_coverage_selfcheck.py`: now requires nightly to include the chaos suite.

### Verification
- `python -m compileall -q .`
- `pytest -q tests/test_chaos_suite_smoke.py tests/test_rubric_coverage_selfcheck.py`

## V74

### Added
- `tools/ui_runtime_smoke.py`: deterministic UI smoke gate (no browser) to catch HTML tail and missing `window.UI` facade.
- `AURION_BUILD_V74.txt`: build marker.
- `tests/test_ui_runtime_smoke_tool.py`: verifies the UI smoke tool runs.

### Changed
- `verify.py` nightly: runs `tools.ui_runtime_smoke` as a hard gate.
- `tests/test_rubric_coverage_selfcheck.py`: requires nightly to include `tools.ui_runtime_smoke`.

### Verification
- `python -m compileall -q .`
- `pytest -q tests/test_ui_runtime_smoke_tool.py tests/test_rubric_coverage_selfcheck.py`

## V75

### Added
- `tools/ui_browser_smoke.py`: **browser-driven** runtime UI smoke using Playwright with a **system** Chrome/Chromium executable (no Playwright browser download required).
- `AURION_BUILD_V75.txt`: build marker.
- `tests/test_ui_browser_smoke_tool.py`: dry-run test (validates browser discovery and JSON output).

### Changed
- `verify.py` nightly: runs `tools.ui_browser_smoke` as an additional hard gate.
- `tests/test_rubric_coverage_selfcheck.py`: requires nightly to include the browser-driven UI smoke gate.

### Verification
- `python -m compileall -q .`
- `pytest -q tests/test_ui_browser_smoke_tool.py tests/test_rubric_coverage_selfcheck.py`

## V76

### Added
- `tests/test_ui_browser_smoke_flow_contract.py`: ensures the browser smoke includes the live seed->reports->replay flow hooks.
- `AURION_BUILD_V76.txt`: build marker.

### Changed
- `tools/ui_browser_smoke.py`: in **live** mode, runs a minimal deterministic flow via `devSeedDemo(true)` and attempts `replayFromLoadedReport()` after loading reports.
- `verify.py` nightly: always runs browser smoke in **offline** mode; optionally runs **live** mode when `AURION_UI_SMOKE_LIVE=1`.

### Verification
- `python -m compileall -q .`
- `pytest -q tests/test_ui_browser_smoke_tool.py tests/test_ui_browser_smoke_flow_contract.py`

## V77

### Changed
- `verify.py` now runs mechanical repo safety checks in **pr** and **nightly**:
  - `tools.verify.import_boundary_check`: enforces "truth cannot import ops" for `aurion_core/` and `game/`.
  - `tools.verify.no_todos_check`: blocks common task markers and standalone ellipsis lines in code and canonical docs.
- `clients/game_api/service.py`: extracted OPS-only policy helpers into `clients/game_api/service_layers/ops_policy.py`.

### Added
- `tools/verify/import_boundary_check.py`
- `tools/verify/no_todos_check.py`
- `clients/game_api/service_layers/ops_policy.py`
- `BUILD_ID.txt` and updated `RELEASE_ID.txt`/`RELEASE_LABEL.txt`.

### Verification
- `python -m compileall -q .`
- `pytest -q tests/test_rubric_coverage_selfcheck.py`

## V80 (UI modular split)
- Split Telegram MiniApp UI monolith: moved large inline scripts into clients/telegram_mini_app/static/ui/ui_core_impl.js and ui/ui_tabs_impl.js, kept contract anchors + global export hardening inline.
- No behavioral rewrites; static UI contract tests still pass.
