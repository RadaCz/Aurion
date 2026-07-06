@echo off
setlocal enableextensions enabledelayedexpansion
title AURION — First-time Setup

REM =============================================================
REM SETUP_FIRST_TIME.cmd
REM One-button first-time setup for Windows developers.
REM Run this ONCE when you clone the repo or move to a new machine.
REM
REM What it does:
REM   1) Checks Python 3.10+ is on PATH
REM   2) Creates/updates virtualenv (.venv) in the repo root
REM   3) Pip-installs requirements.txt
REM   4) Creates required work directories (_aurion_work_root, logs)
REM   5) Writes a starter .env if none exists
REM   6) Runs a quick sanity import test
REM   7) Prints a "Ready" banner with next steps
REM =============================================================

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
cd /d "%ROOT%"

echo.
echo ============================================================
echo         A U R I O N   F I R S T - T I M E   S E T U P
echo ============================================================
echo.

REM ---- Step 1: Check Python ----
echo [1/7] Checking Python version...
python --version >nul 2>&1
if not "%ERRORLEVEL%"=="0" (
  echo.
  echo  ERROR: Python is not on your PATH.
  echo  Install Python 3.10+ from https://python.org and re-run this script.
  echo  Make sure to check "Add Python to PATH" during installation.
  echo.
  goto :FAIL
)

for /f "tokens=2 delims= " %%V in ('python --version 2^>^&1') do set "PYVER=%%V"
echo  Python %PYVER% found.

REM Extract major.minor
for /f "tokens=1,2 delims=." %%A in ("%PYVER%") do (
  set "PY_MAJOR=%%A"
  set "PY_MINOR=%%B"
)
if %PY_MAJOR% LSS 3 (
  echo  ERROR: Need Python 3.10+, got %PYVER%.
  goto :FAIL
)
if %PY_MAJOR%==3 if %PY_MINOR% LSS 10 (
  echo  WARNING: Python 3.%PY_MINOR% detected. Recommend 3.10+.
)

REM ---- Step 2: Virtualenv ----
echo.
echo [2/7] Setting up virtualenv (.venv)...
if exist ".venv\Scripts\python.exe" (
  echo  .venv already exists — updating.
) else (
  python -m venv .venv
  if not "%ERRORLEVEL%"=="0" (
    echo  ERROR: Failed to create virtualenv.
    goto :FAIL
  )
  echo  .venv created.
)
set "VPYTHON=%ROOT%\.venv\Scripts\python.exe"

REM ---- Step 3: Pip install ----
echo.
echo [3/7] Installing dependencies (this may take a minute)...
"%VPYTHON%" -m pip install --upgrade pip --quiet
if exist "requirements.txt" (
  "%VPYTHON%" -m pip install -r requirements.txt --quiet
  if not "%ERRORLEVEL%"=="0" (
    echo  WARNING: Some packages failed to install. Check requirements.txt.
  ) else (
    echo  Dependencies installed.
  )
) else (
  echo  WARNING: requirements.txt not found — skipping pip install.
)

if exist "requirements-dev.txt" (
  "%VPYTHON%" -m pip install -r requirements-dev.txt --quiet 2>nul
  echo  Dev dependencies installed.
)

REM ---- Step 4: Work directories ----
echo.
echo [4/7] Creating work directories...
set "WORK_ROOT=%ROOT%\..\_ aurion_work_root"
REM Resolve without space
for /f "delims=" %%A in ('python -c "import pathlib; print((pathlib.Path(r'%ROOT:\=/%') / '..' / '_aurion_work_root').resolve())"') do set "WORK_ROOT=%%A"
set "GAME_WORK=%WORK_ROOT%\game_work"
set "LOGS=%WORK_ROOT%\logs"

if not exist "%WORK_ROOT%" mkdir "%WORK_ROOT%" && echo  Created %WORK_ROOT%
if not exist "%GAME_WORK%" mkdir "%GAME_WORK%" && echo  Created %GAME_WORK%
if not exist "%LOGS%"      mkdir "%LOGS%"      && echo  Created %LOGS%

REM ---- Step 5: Starter .env ----
echo.
echo [5/7] Checking .env...
if not exist ".env" (
  if exist "ENV_TEMPLATE_AAA.txt" (
    copy "ENV_TEMPLATE_AAA.txt" ".env" >nul
    echo  Copied ENV_TEMPLATE_AAA.txt -> .env
  ) else (
    (
      echo AURION_PUBLIC_MODE=0
      echo AURION_WORK_ROOT=..\_aurion_work_root
      echo STRIPE_SECRET_KEY=sk_test_REPLACE_ME
      echo STRIPE_WEBHOOK_SECRET=whsec_REPLACE_ME
      echo AURION_OPS_API_KEY=dev_ops_key_change_in_prod
      echo AURION_DEBUG=1
    ) > ".env"
    echo  Created starter .env — fill in real keys before production deploy.
  )
) else (
  echo  .env already exists — leaving it unchanged.
)

REM ---- Step 6: Sanity import ----
echo.
echo [6/7] Running sanity import test...
"%VPYTHON%" -c "import aurion_core; import game; import studio; import clients.game_api.service; print('  Imports OK')"
if not "%ERRORLEVEL%"=="0" (
  echo.
  echo  WARNING: Import test failed. Check Python path and requirements.
  echo  Try: python -c "import aurion_core" to debug.
) else (
  echo  All core imports OK.
)

REM ---- Step 7: Quick pytest smoke ----
echo.
echo [7/7] Running fast smoke tests (T0)...
"%VPYTHON%" -m pytest tests\ -m "smoke or t0" -q --tb=no --no-header 2>nul
if "%ERRORLEVEL%"=="0" (
  echo  Smoke tests passed.
) else (
  echo  Smoke tests had failures — run RUN_TESTS.cmd for details.
)

REM ---- Done ----
echo.
echo ============================================================
echo                  S E T U P   C O M P L E T E
echo ============================================================
echo.
echo  Next steps:
echo   1) Edit .env and fill in your real STRIPE_SECRET_KEY
echo   2) Double-click DEV_QUICK.cmd  to start all servers
echo   3) Double-click GAME_OPEN.cmd  to open the game in browser
echo   4) Run RUN_TESTS.cmd           to run the full test suite
echo.
echo  Docs:  DEPLOY.md  RUNBOOK_ONEPAGE.md  README.md
echo.
pause
exit /b 0

:FAIL
echo.
echo  Setup FAILED. Fix the error above and try again.
echo.
pause
exit /b 1
