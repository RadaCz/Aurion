@echo off
setlocal enableextensions

REM RUN_TESTS.cmd
REM Default: full test run.
REM If pytest-xdist is installed, runs with -n auto.
REM Usage:
REM   RUN_TESTS.cmd            (auto-detect xdist)
REM   RUN_TESTS.cmd --no-xdist (force single-process)

set "ROOT=%~dp0"
cd /d "%ROOT%"

set "FORCE_NO_XDIST=0"
if /I "%~1"=="--no-xdist" set "FORCE_NO_XDIST=1"

REM Detect xdist support by checking pytest --help for -n option.
set "HAS_XDIST=0"
if "%FORCE_NO_XDIST%"=="0" (
  python -m pytest --help | findstr /R /C:"^[ ]*-n[ ]" >nul 2>&1
  if %ERRORLEVEL%==0 set "HAS_XDIST=1"
)

if "%HAS_XDIST%"=="1" (
  echo [RUN_TESTS] pytest -n auto --dist loadgroup
  python -m pytest -n auto --dist loadgroup
  exit /b %ERRORLEVEL%
)

echo [RUN_TESTS] pytest (single process)
python -m pytest
exit /b %ERRORLEVEL%
