@echo off
setlocal EnableExtensions

REM Nightly safe run for MVP 1.0
REM Runs server_boot.py with safe budgets and 20 cycles
REM Writes report to work_root/.aurion/logs/nightly_report.json

set "SCRIPT_DIR=%~dp0"
set "REPO=%SCRIPT_DIR%"
pushd "%REPO%" >nul

REM Run server_boot with safe budgets and 20 cycles
python -m aurion.tools.server_boot --clean --enable studio game organism roadmap --cycles 20
set "BOOT_EXIT=%ERRORLEVEL%"

REM Generate nightly report
set "WORK_ROOT=..\_aurion_work_root"
python -m aurion.tools.nightly_report "%WORK_ROOT%"

popd >nul
exit /b %BOOT_EXIT%
