@echo off
setlocal enableextensions

REM RUN_OPS_CHECKS.cmd
REM Runs the deterministic ops/scoreboard collectors.
REM Usage:
REM   RUN_OPS_CHECKS.cmd [work_root]

set "ROOT=%~dp0"
cd /d "%ROOT%"

set "WORK=%~1"
if "%WORK%"=="" set "WORK=%ROOT%_work"

echo [RUN_OPS_CHECKS] work_root=%WORK%
set "AURION_WORK_ROOT=%WORK%"

call "%ROOT%DEV_SCOREBOARD.cmd"
exit /b %ERRORLEVEL%
