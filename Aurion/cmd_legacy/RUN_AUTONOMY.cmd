@echo off
setlocal
REM Convenience runner for autonomy loop.
REM Usage:
REM   RUN_AUTONOMY.cmd --cycles 5 --max-oracle-calls-total 20

if not exist .venv\Scripts\python.exe (
  echo [AUTONOMY] Missing .venv. Create it and install requirements first.
  exit /b 1
)

.venv\Scripts\python.exe scripts\organism\run_autonomy.py %*
endlocal
