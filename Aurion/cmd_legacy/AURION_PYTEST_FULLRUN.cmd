@echo off
setlocal enableextensions

REM Run a real pytest full-run and import JUnit evidence into scoreboard.
REM
REM Why: tooling never runs pytest (too heavy), but dev-mode scoreboard wants
REM hard evidence for pytest_all_passed / pytest_pass_rate_bps.
REM
REM Usage:
REM   AURION_PYTEST_FULLRUN.cmd              (uses _aurion_work_root)
REM   AURION_PYTEST_FULLRUN.cmd X:\path\wr   (custom work root)

set "ROOT=%~dp0"
set "WORK_ROOT=%ROOT%_aurion_work_root"
if not "%~1"=="" set "WORK_ROOT=%~1"

if not exist "%WORK_ROOT%\.aurion\status" mkdir "%WORK_ROOT%\.aurion\status" >nul 2>nul

set "JUNIT=%WORK_ROOT%\.aurion\status\pytest_fullrun.junit.xml"

echo [AURION] pytest full-run -> %JUNIT%
python -m pytest --junitxml "%JUNIT%"
if errorlevel 1 (
  echo [AURION] pytest failed. Not importing evidence into scoreboard.
  exit /b 1
)

echo [AURION] importing evidence into scoreboard (dev mode)
python -m tools.scoreboard_verify --work-root "%WORK_ROOT%" --seed 1 --mode dev --pytest-junitxml "%JUNIT%"
exit /b %ERRORLEVEL%
