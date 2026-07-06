@echo off
setlocal DISABLEDELAYEDEXPANSION

REM Stack supervisor: One-button run of Studio + Game + Organism + Roadmap (NO CLEAN)
REM Run from repo root (Aurion_v50)
REM This variant does NOT clean/archive workroot, preserving state between runs.

REM Ensure folders exist
if not exist "queue\backlog" mkdir "queue\backlog"
if not exist "queue\done" mkdir "queue\done"
if not exist "queue\failed" mkdir "queue\failed"
if not exist "queue\no_progress" mkdir "queue\no_progress"

REM Work root MUST be outside repo root (core repo guard). Use sibling dir deterministically.
set "WORK_ROOT=..\_aurion_work_root"
if not exist "%WORK_ROOT%" mkdir "%WORK_ROOT%"

REM Run stack supervisor in production mode (no clean)
echo [AURION] Starting stack supervisor (prod mode, NO CLEAN)...
echo [AURION] Work root: %WORK_ROOT%
echo [AURION] Status file: %WORK_ROOT%\.aurion\status\stack_status.json
echo [AURION] Supervisor log: %WORK_ROOT%\.aurion\logs\supervisor.log
echo [AURION] Check stop_reason in status file to see why supervisor stopped.
echo.
python -m aurion.tools.server_boot --no-clean
exit /b %ERRORLEVEL%
