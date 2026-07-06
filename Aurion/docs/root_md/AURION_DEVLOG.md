# AURION_DEVLOG (canonical, append-only)

This file is shipped in every ZIP.

Workflow:
1) Take the latest ZIP.
2) Unpack.
3) Make changes.
4) Run verification.
5) Record exactly what changed (this file).
6) Repack.

---

## V45

### Changes
- Added canonical docs shipped in every ZIP:
  - `AURION_DEVLOG.md`
  - `AURION_ROADMAP.md`

### Verification
- Not run in this environment for V45.
- Last confirmed full suite: V43 on Windows (256 passed in 156.75s).

---

## V46

### Changes
- Added canonical **test matrix** and **organism sharding**:
  - `tests/test_matrix.json` (scope+suite -> path-glob selection)
  - `tools/verify/test_matrix_runner.py` (deterministic collect+sort+shard runner)
  - `VERIFY_TESTS.cmd` (Windows wrapper)
  - `VERIFY_PR_GATE.cmd`, `VERIFY_NIGHTLY.cmd`, `VERIFY_RELEASE.cmd` (gates)

### Verification
- In this environment: JSON schema sanity + runner import sanity.
- Expected verification on Windows:
  - `VERIFY_PR_GATE.cmd` PASS
  - `VERIFY_NIGHTLY.cmd` PASS

## V47

- Added `POWERSHELL_QUICKSTART.md` to prevent PowerShell "command not recognized" confusion for `*.cmd` verify scripts.
- No engine/gameplay changes.

---

## V48

### Changes
- Added static gate:
  - `tools/verify/static_gate.py` (compileall + optional ruff/mypy; explicit summary)
  - `VERIFY_STATIC.cmd`
- PR gate now runs static gate first: `VERIFY_PR_GATE.cmd`.
- Nightly gate now includes `game regression` (golden baseline) in addition to cross regression.
- Added PowerShell wrappers (call `.cmd` via `cmd.exe`):
  - `VERIFY_STATIC.ps1`, `VERIFY_PR_GATE.ps1`, `VERIFY_NIGHTLY.ps1`, `VERIFY_TESTS.ps1`
- Updated `POWERSHELL_QUICKSTART.md` with `.ps1` wrapper usage.

### Verification
- In this environment: runner import sanity + static gate import/run.
- On Windows expected:
  - `pytest` remains 256/256 PASS (no engine changes)
  - `cmd /c VERIFY_PR_GATE.cmd` PASS

## V49

### Changes
- Added **Packaging/Boot gate** as a first-class suite:
  - `tests/test_packaging_boot.py` (asserts required distro files + env loader wiring + PS wrappers)
  - `VERIFY_PACKAGING.cmd` + `VERIFY_PACKAGING.ps1`
- Wired packaging gate into pipelines:
  - `VERIFY_PR_GATE.cmd` now runs `VERIFY_PACKAGING.cmd` after `VERIFY_STATIC.cmd`
  - `VERIFY_RELEASE.cmd` uses `VERIFY_PACKAGING.cmd` (single source of truth)
- Updated `tests/test_matrix.json`:
  - `cross/packaging` now includes `tests/test_packaging_boot.py`

### Verification
- In this environment:
  - `python -m tools.verify.test_matrix_runner --scope cross --suite packaging --shard-size 128` PASS
  - `pytest -q tests/test_packaging_boot.py` PASS

## V50

### Changes
- Added environment preflight:
  - `ENV_CHECK.cmd` (modes: `dev`, `open_beta`)
  - `RUN_OPEN_BETA.cmd` now calls `ENV_CHECK.cmd open_beta` (single-source checks)
- Added boot smoke entrypoint:
  - `VERIFY_BOOT.{cmd,ps1}` (runs `SMOKE_ALL.cmd` as boot sanity gate)
- Added unified pipeline dispatcher:
  - `VERIFY_PIPELINE.{cmd,ps1}` (kinds: `pr`, `nightly`, `release`)
- Nightly pipeline now includes boot sanity:
  - `VERIFY_NIGHTLY.cmd` calls `VERIFY_BOOT.cmd` after PR gate
- Updated packaging contract:
  - `tests/test_packaging_boot.py` now requires `ENV_CHECK.cmd`, `VERIFY_BOOT.*`, `VERIFY_PIPELINE.*`
- Updated `POWERSHELL_QUICKSTART.md` with new command examples

### Verification
- In this environment:
  - `pytest -q tests/test_packaging_boot.py` PASS

## V52
- Fixed `scripts/common/load_env.cmd` to avoid batch parser failures when loading `.env` values containing ':' (e.g., Telegram bot tokens) and Windows paths.
- Updated `POWERSHELL_QUICKSTART.md` with explicit guidance for machines that block unsigned `.ps1` (ExecutionPolicy): use `.cmd` scripts or `cmd /c`.

## V53
- Static gate hardened for real-world Windows dev:
  - `tools/verify/static_gate.py` now captures ruff/mypy output into `.artifacts/static/{ruff,mypy}.{stdout,stderr}.txt`
  - Console output is reduced to concise `[AURION] static: ...` lines.
  - Ruff/mypy failures are reported in `summary.json` but do not fail the gate unless `--enforce-optional` is used.
- Build marker: `AURION_BUILD_V53.txt`

## V54
- FIX: game/mvp/tick_runner.py HERO_SET_SPELL_LOADOUT block was corrupted (used undefined spell_key + overwrote payload loadout). Rewritten to be deterministic and correct.
- FIX: clients/game_api/service.py GET routes now have a safe body dict for player_id resolution; added urllib.parse import to satisfy typing and avoid NameError.
- FIX: clients/telegram_bot/bot.py added _render_minimap_from_worldmap helper so /map works.
- FIX: tools/patch_runner_v1.py imports approval_exists.
- FIX: aurion/organism.py crash-loop freeze call now uses freeze() (was _set_freeze undefined).
- NOTE: compileall OK in this build.

## V55
- Static gate: ruff/mypy output captured to artifacts; optional failures do not fail pipeline by default.
- VERIFY_STATIC.cmd uses cross-platform artifacts path (.artifacts/static).

## V56
- Flattened zip root (no nested aurion_v54/).
- Replaced verify script jungle with a single canonical entrypoint: verify.py + VERIFY.cmd.
- Updated packaging contract test to match minimal entrypoints.
- Updated POWERSHELL_QUICKSTART.md to prevent python-vs-cmd mistake.

## V57
- UI: Promoted the player-facing onboarding accelerator into the main open beta header: **⚡ Auto: New player (60s)**.
  - Calls `/api/game/onboarding/advance` (AUTO) and then guides to report/replay.
  - No dev-only endpoints (no `dev_seed_demo`) are required.
- Docs: Updated `OPEN_BETA_PLAYBOOK.md` with a short E2E player flow: `RUN_OPEN_BETA.cmd` → open `http://127.0.0.1:8088/` → **New Game** → **⚡ Auto**.
- Tests (spot-check): PASS `tests/test_beta_open_flow.py`, `tests/test_game_happy_path_e2e.py`, `tests/test_vertical_slice_gating_api.py`.
- Build marker: `AURION_BUILD_V57.txt`

## V58
- UI: Village Home now renders Buildings table with deterministic ordering and one-click Upgrade buttons (uses ActionBar build command).
- UI: Troops block now renders dynamically (all troop types with count>0).
- Tests: verified game E2E + beta open flow + market + alliance subset (6 tests).

## V59
- Added single-process local play runner:
  - `RUN_PLAY.cmd` + `play.py`
  - Game API serves MiniApp UI on `http://127.0.0.1:8098/` (single origin)
  - Auto ticker runs in-process (default 2s)
- Updated `OPEN_BETA_PLAYBOOK.md` with two launch modes (RUN_PLAY vs RUN_OPEN_BETA).
- Packaging contract updated to require `RUN_PLAY.cmd` + `play.py`.
- Tests: PASS `tests/test_packaging_boot.py`, `tests/test_game_happy_path_e2e.py`, `tests/test_beta_open_flow.py`.

## V60
- Docs (Windows ergonomie): unified PowerShell examples to always use `.\` prefix.
- Docs: fixed README VERIFY usage to match `verify.py` modes (`pr/nightly/tests/static`).
- Build marker: `AURION_BUILD_V60.txt`

## V61
- UI hardening (MiniApp index): exported critical onclick handlers to `window.*` and added back-compat aliases.
  - Fixes console `ReferenceError` class failures when older UI markup calls renamed/typo handlers.
- Build marker: `AURION_BUILD_V61.txt`

## V62
- UI (Travian-like): PLAY mode defaults to Map tab and forces a Map render on boot.
- UI (Map feel): increased map tile size on desktop (responsive downscale on narrow screens).
- Tests: added `tests/test_ui_default_map_surface.py` to guard the Map-first UX contract.
- Build marker: `AURION_BUILD_V62.txt`

## V63
- UI (MiniApp): PLAY layout hardened for Travian feel.
  - Map card gets sticky header, collapsible legend, and sticky action buttons.
  - PLAY shell desktop columns widened (map-first) and responsive stacking on narrow screens.
- Tests: added static UI contract guard for map-first layout.

## V64
- UI (MiniApp): added a visual **Village Scene** surface (MVP) with fixed build pads.
  - Shows a village picture-like scene and overlays deterministic pads (Farm/Lumber/Clay/Iron/Crop/Warehouse/Barracks/Wall/Workshop/Academy).
  - Clicking a pad enqueues a BUILD for that building type (server still enforces build rules).
  - Village tab now renders Village Scene above Village Home.
- Refresh loop: `refreshAll()` triggers `renderVillageScene()`.
- Tests: added `tests/test_ui_village_scene_contract.py` to guard the new Village Scene contract.

## V65
- Truth (Game): introduced deterministic **village layout** object stored in `villages.json`.
  - `village.layout` schema: `village_layout_v1` with `fixed`, `placements`, `free_pads`.
  - Layout is created on `REGISTER` and `FOUND_VILLAGE` and pre-populated for starting buildings.
- Commands (Game): `BUILD` now deterministically assigns (or validates) a **slot_id** for the building.
  - Optional payload: `slot_id`/`slot` (server validates against fixed pads / free pad pool).
  - `BUILD_QUEUED` event payload includes `slot_id`.
- UI (MiniApp): Village Scene now reads `village.layout.placements` and shows "Other buildings" list for any non-fixed placements.
- Tests: added `tests/test_village_layout_v1.py` to enforce layout existence + deterministic slot assignment.
- Build marker: `AURION_BUILD_V65.txt`


## V66
- MiniApp: Village now uses truth-level slot placement (BUILD sends slot_id when clicking pads).
- MiniApp: Added Town slots board (inner_01..inner_24) with build-at-slot menu.
- UI hardening: buildAtSlot exported via UI GLOBAL EXPORTS.
- Tests: added test_ui_village_board_contract.py.

## V67
- MiniApp (Travian feel): slot-aware build menu with **Build vs Upgrade** behavior.
  - Selecting a slot now shows Upgrade when occupied, otherwise Build.
  - Fixed slots are constrained to their fixed building type.
  - Clicking village pads selects the corresponding slot in the board.
- Tests: added `tests/test_ui_village_build_menu_contract.py`.
- Build marker: `AURION_BUILD_V67.txt`


## V68
- MiniApp (Reports/Replay): opening a report auto-loads its replay when report contains replay_ref.
- MiniApp: added "Replay loaded report" control in Reports panel (reads current report JSON and loads replay_ref).
- Tests: added tests/test_ui_report_autoloads_replay.py to guard the report→replay autoload contract.
- Build marker: AURION_BUILD_V68.txt

## V69

- verify.py: nightly mode now runs tool gates (blackout_test, balance_loop, long_run_sim) after pytest.
- tests: add rubric gate self-check + UI click-surface contract.

## V71
- UI: add ui_actions.js facade (window.UI), fix index.html trailing JS, include facade script.
- Docs: add CHANGELOG.md, build marker AURION_BUILD_V71.txt.

## V72
- Nightly budgets: `verify.py nightly` now parses tool reports and enforces hard budgets (tps/reject_ratio + long_run ok).
- Tools: `tools/long_run_sim.py` now writes `reports/long_run_sim.json` (canonical) into the workdir for gate/postmortem.
- Tests: added `tests/test_long_run_sim_writes_report.py`; rubric self-check extended to require budget enforcement.
- Build marker: `AURION_BUILD_V72.txt`
