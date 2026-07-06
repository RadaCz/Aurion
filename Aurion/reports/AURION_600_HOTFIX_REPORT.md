# AURION 600 Hotfix Report

Input archive: Aurion_599.zip
Output archive: Aurion_600.zip

## Fixed failures

1. `tests/test_public_alpha_http_flow.py::test_public_alpha_http_flow`
   - Root cause: `/api/game/demo_new_player` sent the success JSON body and then continued through the GET router.
   - Fix: add an explicit `return` immediately after the success response.

2. `tests/test_game_export_endpoint_rejects_payload_drift_v1.py::test_game_export_endpoint_rejects_payload_drift`
3. `tests/test_game_export_endpoint_sha_fields_point_to_payload_v1.py::test_game_export_endpoint_sha_fields_point_to_payload_v1`
   - Root cause: first export request builds the MVP bundle with CPU-heavy ZIP deflate compression.
   - Windows xdist runs multiple local HTTP servers at once; the endpoint can exceed the 5 second HTTP client timeout under IO pressure.
   - Fix: keep deterministic ZIP metadata and ordering, but write the test/export bundle with `ZIP_STORED`.

## Files changed

- `clients/game_api/service.py`
- `tools/game_export_bundle_v1.py`
- `docs/GOLD_0.md`

## Verification run in container

```text
python -m py_compile clients/game_api/service.py tools/game_export_bundle_v1.py
python scripts/freeze_manifest.py --verify
pytest -q tests/test_public_alpha_http_flow.py::test_public_alpha_http_flow tests/test_game_export_endpoint_rejects_payload_drift_v1.py::test_game_export_endpoint_rejects_payload_drift tests/test_game_export_endpoint_sha_fields_point_to_payload_v1.py::test_game_export_endpoint_sha_fields_point_to_payload_v1 tests/test_freeze_manifest_verify.py::test_freeze_manifest_verify_passes
pytest -q tests/test_game_export_* tests/test_public_alpha_http_flow.py
pytest -q tests/test_dao_rate_limit_xdist_isolation_v1.py tests/test_dungeon_enter_xy_payload_v1.py tests/test_service_duplicate_paths_v1.py tests/test_service_size_contract_v1.py tests/test_test_manifest_v1.py
```

Observed:

```text
4 passed in 6.07s
26 passed in 17.37s
11 passed in 2.95s
python_files_syntax_errors 0
Manifest verification PASS
```

## Required Windows verification

Run from the unpacked project root:

```powershell
pytest -n auto
```

Expected target:

```text
0 failed
1 skipped
```
