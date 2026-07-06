@echo off
setlocal enableextensions

REM Aurion Open Beta launcher (Windows)
REM Deterministic runtime: tick-based, file-based state.

set ROOT=%~dp0
cd /d %ROOT%

REM Workdir: keep inside repo for local beta; user may override.
if "%AURION_WORKDIR%"=="" set AURION_WORKDIR=%ROOT%workdir_beta

REM Fixed localhost port for beta.
if "%AURION_PORT%"=="" set AURION_PORT=8098

REM --- Preconditions
python -c "import sys; print(sys.executable)" >nul 2>nul
if errorlevel 1 (
  echo.
  echo [BETA] ERROR: Python not found on PATH.
  echo [BETA] Install Python 3.10+ and ensure 'python' works in CMD.
  pause
  exit /b 2
)

REM Port busy check (best-effort, no admin needed)
for /f "tokens=*" %%A in ('netstat -ano ^| findstr /R /C:":%AURION_PORT% .*LISTENING"') do (
  echo.
  echo [BETA] ERROR: Port %AURION_PORT% is already in use.
  echo [BETA] Close the other process or set AURION_PORT to a free port.
  pause
  exit /b 3
)

REM --- 1) Start server (serves Web UI + API)
set WEB_ROOT=%ROOT%clients\game_api\web_ui
start "AURION_SERVER" cmd /c "python -m clients.game_api.service --workdir %AURION_WORKDIR% --port %AURION_PORT% --web-root %WEB_ROOT%"

REM --- 2) Wait for /api/health (no time.sleep; bounded deterministic loop)
python -c "import urllib.request, json; import sys; port=int(r'%AURION_PORT%'); ok=False; last='';
for _i in range(250):
  try:
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health', timeout=0.2) as r:
      raw=r.read().decode('utf-8', errors='replace');
      try:
        j=json.loads(raw);
      except ValueError:
        j={};
      ok=bool(j.get('ok'));
      if ok:
        break
      last=raw
  except (OSError, ValueError) as e:
    last=str(e)

print('[BETA] health_ok='+str(ok));
if not ok:
  print('[BETA] last_error='+str(last));
sys.exit(0 if ok else 1)"
if errorlevel 1 (
  echo.
  echo [BETA] ERROR: Server health gate failed.
  echo [BETA] Tip: check the server console output for the exact failure.
  pause
  exit /b 4
)

REM --- 3) Deterministic beta health gate (file-based, offline)
python -c "from tools.beta_health_gate import check_beta_health; import json,sys; r=check_beta_health(r'%AURION_WORKDIR%'); print(json.dumps(r,indent=2,sort_keys=True)); sys.exit(0 if r.get('ok') else 1)"
if errorlevel 1 (
  echo.
  echo [BETA] ERROR: Beta health gate FAILED.
  echo [BETA] Fix the reported issue(s) or RESET WORLD in the UI.
  pause
  exit /b 5
)

REM --- 4) Open browser
start "AURION_GAME" http://127.0.0.1:%AURION_PORT%/game

echo.
echo [BETA] Aurion beta started.
echo [BETA] Workdir: %AURION_WORKDIR%
echo [BETA] URL: http://127.0.0.1:%AURION_PORT%/game
echo [BETA] CTRL+C in the server window to stop.
echo.

endlocal
