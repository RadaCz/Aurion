@echo off
setlocal EnableExtensions EnableDelayedExpansion

REM One-shot setup + run for Windows (MVP)
REM   1) create venv in .venv
REM   2) install editable package
REM   3) set env vars
REM   4) run RUN_WEB.cmd

if not exist .venv (
  py -3 -m venv .venv
)
call .venv\Scripts\activate.bat

python -m pip install --upgrade pip >nul
python -m pip install -e .

REM Defaults (override in shell/env as needed)
REM IMPORTANT: data/workdir must be OUTSIDE repo root (repo_guard).
if "%AURION_DATA_DIR%"=="" (
  if not "%LOCALAPPDATA%"=="" (
    set "AURION_DATA_DIR=%LOCALAPPDATA%\AurionData\aurion_data_dev"
  ) else (
    set "AURION_DATA_DIR=%TEMP%\aurion_data_dev"
  )
)
REM DEV_MODE is OFF by default (release-candidate).
REM Enable only if explicitly requested:
REM   SETUP_AND_RUN_WEB.cmd --dev
if /I "%~1"=="--dev" (
  set "AURION_DEV_MODE=1"
) else (
  REM If caller didn't ask for dev, clear it to avoid accidental dev-only endpoints.
  set "AURION_DEV_MODE="
)
if "%AURION_TICKER_STRICT%"=="" (
  set "AURION_TICKER_STRICT=1"
)

call RUN_WEB.cmd

endlocal
