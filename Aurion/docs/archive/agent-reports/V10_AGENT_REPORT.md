# AurionZ v10 — Agent Report

## Mode

Forensic consolidation + ops/support patch.

Runtime evidence has priority over this report. This build assumes v9 was full-green on Windows, then adds one deterministic closed-alpha tester hand-off lane.

## Changes

- Added `tools/tester_packet_export_v1.py`.
- Added `tests/test_tester_packet_export_v1.py`.
- Added `RUN_TESTER_PACKET.cmd`.
- Updated `FRIEND_TESTER_GUIDE.md` with packet generation instructions.
- Updated `docs/10_MIN_PLAYTEST.md` with tester packet hand-off notes.
- Added `docs/V10_NEXT_STEPS.md`.
- Updated `AURION_STATUS.md` to v610.
- Added `AURION_VERSION_V610.txt`.
- Regenerated `tests/TEST_MANIFEST.json`.

## Contract

Inputs:

- `tester_id`: string, 1-48 chars, `[A-Za-z0-9_-]` only.
- `tick`: non-negative integer supplied by the operator.
- `out_dir`: output directory path.

Outputs:

- Deterministic ZIP under `out_dir` containing:
  - `README.md`
  - `docs/FRIEND_TESTER_GUIDE.md`
  - `docs/10_MIN_PLAYTEST.md`
  - `docs/PRODUCT_LOCK.md`
  - `feedback/README.md`
  - `feedback/feedback_template.json`
  - `tester_packet_manifest.json`

Invariants:

1. After success, the ZIP entry list is sorted and stable.
2. After success, ZIP metadata timestamps are fixed to 1980-01-01 00:00:00.
3. The feedback template validates against `alpha_feedback_v1`.
4. Invalid tester ids fail closed with `invalid_tester_id`.
5. Negative ticks fail closed with `tick_must_be_non_negative`.
6. The tool does not read wall-clock time, randomness, network, or game state.
7. The tool does not mutate Core/game truth-state.

Failure modes:

- `invalid_tester_id`
- `tick_must_be_non_negative`
- `cannot_create_out_dir`
- `zip_write_failed`

Determinism:

- Deterministic for identical source docs, tester_id, tick, and output environment.

Side effects:

- Creates `out_dir` if needed.
- Writes exactly one ZIP on success.
- Prints canonical JSON result to stdout.

Thread/process safety:

- Safe for separate tester ids or separate output directories.
- Same output path concurrently is not guaranteed safe.

## Verified

- `python -m pytest -q tests/test_tester_packet_export_v1.py tests/test_alpha_feedback_validate_v1.py`
- `python -m tools.tester_packet_export_v1 --tester-id friend_001 --tick 0 --out-dir /tmp/aurion_packet_test`
- `python -m pytest -q tests/test_tester_packet_export_v1.py tests/test_aurion_status_is_current_v1.py tests/test_test_manifest_v1.py`
- `python -m pytest -q -m t0`
- `python -m pytest -q -m "t1 and not slow_io and not longrun"`
- `python -m compileall -q clients game tools aurion aurion_core studio scripts tests`
- `python -m pytest -q tests/test_closed_alpha_gate_v1.py tests/test_opus_4_8_closed_alpha_complete_v1.py`

## Not changed

- `clients/game_api/service.py`
- `game/mvp/tick_runner.py`
- Core simulation semantics
- Token/NFT/DAO treasury/real-money behavior
