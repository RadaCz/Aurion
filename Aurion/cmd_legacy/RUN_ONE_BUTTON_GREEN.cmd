@echo off
setlocal enabledelayedexpansion

REM One-button, fail-closed green run:
REM 1) Environment sanity
REM 2) Freeze manifest verify
REM 3) Pytest full suite with xdist (auto installs pytest-xdist if missing)
REM 4) Optional UI gate (Playwright) if available
REM
REM Exit codes:
REM 0 = all required checks PASS
REM 2 = missing hard prerequisite (python/pytest)
REM 10 = freeze manifest verify failed
REM 20 = pytest failed
REM 30 = ui gate failed

call ENV_CHECK.cmd
if errorlevel 1 (
  echo [FAIL] ENV_CHECK failed.
  exit /b 2
)

echo [STEP] Freeze manifest verify...
python scripts\freeze_manifest.py --verify
if errorlevel 1 (
  echo [FAIL] freeze_manifest verify failed.
  exit /b 10
)

echo [STEP] Ensure pytest-xdist...
python -m pip show pytest-xdist >nul 2>nul
if errorlevel 1 (
  python -m pip install pytest-xdist
  if errorlevel 1 (
    echo [FAIL] Could not install pytest-xdist.
    exit /b 2
  )
)

echo [STEP] Pytest full suite (xdist)...
pytest -n auto --dist loadgroup
if errorlevel 1 (
  echo [FAIL] pytest failed.
  exit /b 20
)

echo [STEP] Optional UI gate (Playwright) if installed...
python -c "import playwright" >nul 2>nul
if errorlevel 1 (
  echo [SKIP] Playwright not installed. UI gate skipped.
  echo [OK] Required checks PASS.
  exit /b 0
)

python -c "import playwright.sync_api" >nul 2>nul
if errorlevel 1 (
  echo [SKIP] Playwright sync API not available. UI gate skipped.
  echo [OK] Required checks PASS.
  exit /b 0
)

REM If the browser runtime is missing, RUN_UI_TESTS.cmd will install it.
call RUN_UI_TESTS.cmd
if errorlevel 1 (
  echo [FAIL] UI gate failed.
  exit /b 30
)

echo [OK] All checks PASS.
exit /b 0
