# Testing

This repository has a large test suite. The goal is to keep **fast feedback**
available locally, while preserving the ability to run the full suite when
needed.

## Quick commands (Windows)

- `RUN_TESTS_T0.cmd`
  - Minimal gate tests (`-m "t0"`).
  - Intended for very frequent runs.

- `RUN_TESTS_SMOKE.cmd`
  - Fast run (`-m "t0 or smoke"`).
  - Suitable before pushing / packaging.

- `RUN_TESTS_SMOKE_T0.cmd`
  - Pure fast smoke (`-m "smoke and t0"`).
  - Must not boot HTTP servers.

- `RUN_TESTS_SMOKE_T1.cmd`
  - E2E smoke (`-m "smoke and t1"`).
  - Boots the local API server and checks shipped surfaces.

- `RUN_TESTS_LONGRUN.cmd`
  - Soak lane (`tests_longrun/` + `--run-longrun`).
  - Not part of the default discovery path.

## Markers

Markers are declared in `pytest.ini`.

Typical intent:

- `t0`: fastest invariants and guard rails (locks, forbidden patterns, truth boundaries)
- `smoke`: very fast “does it boot / does it answer” checks
- `determinism`: tests that assert stable outputs across runs/platforms
- `golden`: proof/golden-baseline tests (run after behavior changes)
- `longrun`: soak tests

## Longrun lane

Longrun tests live under `tests_longrun/` so the default `pytest` run remains
stable. Run them explicitly:

```bash
pytest -q tests_longrun --run-longrun
```

## Inventory report

To see marker coverage without importing any tests:

```bash
python scripts/pytest_inventory.py
```

You can also write the report to a file:

```bash
python scripts/pytest_inventory.py --out docs/_generated/test_inventory.json
```

## CORS preflight gate

Web clients rely on CORS preflight behavior. The suite includes a small smoke
test that verifies:

- `OPTIONS` returns `204`
- CORS allow-* headers are present when an `Origin` header is supplied

See: `tests/test_cors_preflight_smoke.py`


## Shared Game API test server helper

HTTP tests should boot the API via `tests/_helpers/game_api_server.py` (context manager `start_game_api_server`).

- No `time.sleep` in tests
- Always closes sockets: `shutdown` + `server_close` + thread join

## Test hygiene guards

The default suite must remain stable and non-flaky.

Rules:

- Do not use `time.sleep()` in tests.
- Do not use `urllib.request` in tests.
- Do not define ad-hoc HTTP helpers inside test files; use `tests/_helpers/http_client.py`.
- Do not import or call `create_server` in test files; start the Game API via `tests/_helpers/game_api_server.py`.

Enforcement:

- `tests/test_test_hygiene_guards.py` (marked `t0` + `hygiene`).

## Naming and markers contract

Test file names are part of the developer API and must not lie.

Rules (strict):

- If a file name contains `_smoke`, it carries marker `smoke`.
- Smoke lane is fast lane: every file with marker `smoke` also carries `t0` or `t1`.
- If a file name suggests determinism (`*determinism*`), it carries marker `determinism`.
- If a file name contains `_longrun`, it carries marker `longrun`.
- If a file name implies API (`test_game_api_*` or `*_api_*`), it carries marker `api`.

Enforcement:

- `tests/test_test_naming_contract.py` (marked `t0` + `hygiene`).

Audit tooling:

- `python scripts/audit_tests_markers.py > docs/TESTS_MARKERS_AUDIT.md`
