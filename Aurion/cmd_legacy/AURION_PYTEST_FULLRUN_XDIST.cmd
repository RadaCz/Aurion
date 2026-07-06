@echo off
setlocal enableextensions enabledelayedexpansion

REM Run pytest full-run in parallel (pytest-xdist) when available and import JUnit evidence into scoreboard.
REM Falls back to single-process pytest when xdist is not installed.
REM
REM Usage:
REM   AURION_PYTEST_FULLRUN_XDIST.cmd              (uses _aurion_work_root)
REM   AURION_PYTEST_FULLRUN_XDIST.cmd X:\path\wr   (custom work root)

set "ROOT=%~dp0"
set "WORK_ROOT=%ROOT%_aurion_work_root"
if not "%~1"=="" set "WORK_ROOT=%~1"

if not exist "%WORK_ROOT%\.aurion\status" mkdir "%WORK_ROOT%\.aurion\status" >nul 2>nul

set "JUNIT=%WORK_ROOT%\.aurion\status\pytest_fullrun.junit.xml"

REM Detect xdist support (presence of -n option).
set "XDIST_OPTS="
python -m pytest -h >"%WORK_ROOT%\.aurion\status\pytest_help.txt" 2>&1
findstr /C:"-n numprocesses" "%WORK_ROOT%\.aurion\status\pytest_help.txt" >nul 2>nul
if %ERRORLEVEL%==0 (
  set "XDIST_OPTS=-n auto --dist loadgroup"
)

echo [AURION] pytest full-run %XDIST_OPTS% -> %JUNIT%
python -m pytest %XDIST_OPTS% --junitxml "%JUNIT%"
if errorlevel 1 (
  echo [AURION] pytest failed. Not importing evidence into scoreboard.
  exit /b 1
)

echo [AURION] importing evidence into scoreboard (dev mode)
python -m tools.scoreboard_verify --work-root "%WORK_ROOT%" --seed 1 --mode dev --pytest-junitxml "%JUNIT%"
exit /b %ERRORLEVEL%
