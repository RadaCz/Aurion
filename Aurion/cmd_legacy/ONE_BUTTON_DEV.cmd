@echo off
setlocal DISABLEDELAYEDEXPANSION

REM Stack supervisor: One-button run in DEV mode (with dry-run for organism)
REM Run from repo root (Aurion_v50)

REM Ensure folders exist
if not exist "queue\backlog" mkdir "queue\backlog"
if not exist "queue\done" mkdir "queue\done"
if not exist "queue\failed" mkdir "queue\failed"
if not exist "queue\no_progress" mkdir "queue\no_progress"

REM Work root MUST be outside repo root (core repo guard). Use sibling dir deterministically.
set "WORK_ROOT=..\_aurion_work_root"
if not exist "%WORK_ROOT%" mkdir "%WORK_ROOT%"

REM Run stack supervisor in dev mode (dry-run for organism)
echo [AURION] Starting stack supervisor (dev mode, dry-run)...
python -m aurion.tools.stack_supervisor --queue-root queue --work-root "%WORK_ROOT%" --enable studio game organism roadmap --mode dev --max-cycles 1 --dry-run
exit /b %ERRORLEVEL%
