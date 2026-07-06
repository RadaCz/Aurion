@echo off
setlocal

cd /d "%~dp0\..\.."

set "PY=C:\Users\Rada\AppData\Local\Programs\Python\Python310\python.exe"
set "API=http://127.0.0.1:7860"
set "SEED_BASE=200000"

if "%~1"=="" (
  echo FAIL: missing run_id
  echo Usage: tools\sd\RUN_PROMPTBOOK_OVERNIGHT.cmd run_night001
  exit /b 1
)

echo [AURION] Starting promptbook runner for run_id: %~1
echo [AURION] API: %API%
echo [AURION] Seed base: %SEED_BASE%
echo [AURION] Python: %PY%

"%PY%" -c "import requests" >nul 2>nul
if errorlevel 1 (
  echo [AURION] Installing requests into: %PY%
  "%PY%" -m pip install --upgrade pip >nul 2>nul
  "%PY%" -m pip install -r tools\sd\requirements.txt
)

"%PY%" tools\sd\run_promptbook.py --api %API% --promptbook tools\sd\promptbook.json --out sd_runs --run-id %~1 --seed-base %SEED_BASE%
set "RC=%ERRORLEVEL%"

echo [AURION] Done. Exit code: %RC%
endlocal & exit /b %RC%
