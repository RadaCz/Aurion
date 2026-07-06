@echo off
setlocal
REM Deterministic quick verification ("minefield" checks)
REM - freeze manifest checkpoint
REM - test manifest up-to-date
REM - key map guidance and pressure regressions

python scripts/freeze_manifest.py --verify || exit /b 1

pytest -q ^
  tests/test_freeze_manifest_verify.py ^
  tests/test_test_manifest_v1.py::test_test_manifest_is_up_to_date_v1 ^
  tests/test_map_guidance_v1.py ^
  tests/test_progress_pressure_v1.py ^
  tests/test_status_includes_map_guidance_v1.py || exit /b 1

echo OK
