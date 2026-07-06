@echo off
setlocal DISABLEDELAYEDEXPANSION

REM Run from repo root (Aurion_v48)

REM Ensure folders exist
if not exist "queue\backlog" mkdir "queue\backlog"
if not exist "queue\done" mkdir "queue\done"
if not exist "queue\failed" mkdir "queue\failed"
REM Work root MUST be outside repo root (core repo guard). Use sibling dir deterministically.
set "WORK_ROOT=..\_aurion_work_root"
if not exist "%WORK_ROOT%" mkdir "%WORK_ROOT%"

REM V48: Impulse generator will auto-create work items if backlog is empty
REM No manual seeding needed - organism is truly "living"

REM Decide online/offline without delayed expansion (keys may contain '!')
if defined OPENAI_API_KEY (
  echo [AURION] LIVE mode (Oracle enabled)
  python -m aurion.tools.organism_live_cli queue "%WORK_ROOT%" --max 10 --oracle-max 2 --rounds 3
  exit /b %ERRORLEVEL%
) else (
  echo [AURION] OFFLINE mode (Oracle disabled). To enable:
  echo   PowerShell:  $env:OPENAI_API_KEY='sk-...'
  echo.
  python -m aurion.tools.backlog_loop_cli queue "%WORK_ROOT%" --max 10
  exit /b %ERRORLEVEL%
)
