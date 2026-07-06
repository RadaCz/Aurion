@echo off
setlocal EnableExtensions

REM One-button boot for Aurion MVP 1.0
REM Starts supervisor with safe budgets and clean boot (archive workroot)

set "SCRIPT_DIR=%~dp0"
set "REPO=%SCRIPT_DIR%"
set "WORK_ROOT=..\_aurion_work_root"
pushd "%REPO%" >nul

echo [AURION] Starting stack supervisor (prod mode, CLEAN BOOT)...
echo [AURION] Work root: %WORK_ROOT%
echo [AURION] Status file: %WORK_ROOT%\.aurion\status\stack_status.json
echo [AURION] Supervisor log: %WORK_ROOT%\.aurion\logs\supervisor.log
echo [AURION] Check stop_reason in status file to see why supervisor stopped.
echo.

python -m aurion.tools.server_boot --clean --enable studio game organism roadmap %*

popd >nul
exit /b %errorlevel%
