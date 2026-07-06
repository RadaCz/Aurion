@echo off
setlocal enableextensions enabledelayedexpansion

REM Strict full CI: requires pytest-xdist and requires freeze manifest verify to pass.
REM This script is fail-closed: any mismatch stops the run.

set "ROOT=%~dp0"
set "WORK_ROOT=%ROOT%_aurion_work_root"
if not "%~1"=="" set "WORK_ROOT=%~1"

if not exist "%WORK_ROOT%\.aurion\status" mkdir "%WORK_ROOT%\.aurion\status" >nul 2>nul

set "JUNIT=%WORK_ROOT%\.aurion\status\pytest_fullrun.junit.xml"

echo [AURION] freeze manifest verify
python -m scripts.freeze_manifest --verify
if errorlevel 1 (
  echo [AURION] freeze manifest verify FAILED. Refusing to run tests.
  exit /b 1
)

echo [AURION] verifying pytest-xdist is installed
python -m pytest -h >"%WORK_ROOT%\.aurion\status\pytest_help.txt" 2>&1
findstr /C:"-n numprocesses" "%WORK_ROOT%\.aurion\status\pytest_help.txt" >nul 2>nul
if not %ERRORLEVEL%==0 (
  echo [AURION] pytest-xdist is NOT installed. Install it and re-run:
  echo [AURION]   pip install pytest-xdist
  exit /b 2
)

echo [AURION] pytest full-run -n auto --dist loadfile -> %JUNIT%
python -m pytest -n auto --dist loadfile --junitxml "%JUNIT%"
if errorlevel 1 (
  echo [AURION] pytest failed. Not importing evidence into scoreboard.
  exit /b 1
)

echo [AURION] importing evidence into scoreboard (dev mode)
python -m tools.scoreboard_verify --work-root "%WORK_ROOT%" --seed 1 --mode dev --pytest-junitxml "%JUNIT%"
exit /b %ERRORLEVEL%
