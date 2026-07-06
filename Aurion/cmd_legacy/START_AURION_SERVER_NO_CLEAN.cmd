@echo off
setlocal EnableExtensions

REM One-button boot for Aurion MVP 1.0 (no clean boot)
REM Starts supervisor with safe budgets but keeps existing workroot

set "SCRIPT_DIR=%~dp0"
set "REPO=%SCRIPT_DIR%"
pushd "%REPO%" >nul

python -m aurion.tools.server_boot --no-clean --enable studio game organism roadmap

popd >nul
exit /b %errorlevel%
