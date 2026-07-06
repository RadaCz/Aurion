@echo off
setlocal enableextensions

REM Resolve repo root for predictable relative paths (works on double-click).
set "ROOT=%~dp0"
REM Normalize: remove trailing backslash for path joins.
if "%ROOT:~-1%"=="\\" set "ROOT=%ROOT:~0,-1%"

REM AAA product portal start (Windows).
REM Starts all services in the BACKGROUND (no extra windows) and logs to WORK_ROOT\logs.
REM
REM Endpoints:
REM   Web (landing):              http://127.0.0.1:7070/
REM   Studio HTTP API:            http://127.0.0.1:8080/
REM   Game API + Web UI:          http://127.0.0.1:8098/
REM
REM Workroot: kept OUTSIDE repo.

REM Map-first UX feature gates (UI-only projections; no engine side-effects).
REM Allow callers to override by setting env vars before invoking.
if "%AURION_UI_PVP_TARGETS%"=="" set "AURION_UI_PVP_TARGETS=1"
if "%AURION_UI_WORLD_GOAL_TILE%"=="" set "AURION_UI_WORLD_GOAL_TILE=1"
if "%AURION_UI_TILE_REGION%"=="" set "AURION_UI_TILE_REGION=1"
if "%AURION_UI_TILE_REGION_OWNER%"=="" set "AURION_UI_TILE_REGION_OWNER=1"

REM Resolve work root to an absolute path (stable even if user runs from another cwd).
set "ROOT_PY=%ROOT:\=/%"
for /f "delims=" %%A in ('python -c "import pathlib; print((pathlib.Path(r'%ROOT_PY%') / '..' / '_aurion_work_root').resolve())"') do set "WORK_ROOT=%%A"
set "GAME_WORK=%WORK_ROOT%\game_work"
set "LOGS=%WORK_ROOT%\logs"

if not exist "%WORK_ROOT%" mkdir "%WORK_ROOT%" >nul 2>nul
if not exist "%GAME_WORK%" mkdir "%GAME_WORK%" >nul 2>nul
if not exist "%LOGS%" mkdir "%LOGS%" >nul 2>nul

REM Demo vertical slice: first-blood rewards + VS1 UI gating (golden baseline stays off by default).
python -c "from pathlib import Path; from game.mvp.world_config import load_world_config, save_world_config; from tools.enable_vertical_slice_v1 import enable_vs1; wd=Path(r'%GAME_WORK%'); enable_vs1(str(wd)); cfg=load_world_config(str(wd)) if (wd/'world_config.json').exists() else {}; dng=cfg.get('dungeon') if isinstance(cfg.get('dungeon'), dict) else {}; dng['run_enabled']=True; cfg['dungeon']=dng; save_world_config(str(wd), cfg) if cfg else None" >nul 2>nul

REM Studio auth bootstrap (local demo).
REM Always (re)create demo/admin users deterministically.
python -c "from studio.auth import create_user; import pathlib; base=str(pathlib.Path(r'%WORK_ROOT%')); create_user(base,'demo','demo',['user']); create_user(base,'admin','admin',['admin','user']);"
if not "%ERRORLEVEL%"=="0" (
  echo [AAA] ERROR: failed to bootstrap demo users.
  echo [AAA] This indicates a Python import/runtime error.
  echo.
  pause
  exit /b 10
)

echo [AAA] Starting Studio (8080) in background...
REM NOTE: In CMD, backslash does NOT escape quotes. Use ^ to escape redirection operators inside the quoted /c string.
start "" /b cmd /c ^"python -m studio.http_api_cli ^"%WORK_ROOT%^" --host 127.0.0.1 --port 8080 1^>^"%LOGS%\studio_8080.log^" 2^>^"%LOGS%\studio_8080.err.log^"^"

echo [AAA] Starting Game API + Web UI (8098) in background...
start "" /b cmd /c ^"python -m clients.game_api.service --workdir ^"%GAME_WORK%^" --host 127.0.0.1 --port 8098 --web-root ^"clients\game_api\web_ui^" 1^>^"%LOGS%\game_8098.log^" 2^>^"%LOGS%\game_8098.err.log^"^"

REM Optional landing web (7070). For single-origin play, do not start it.
if "%AURION_SINGLE_ORIGIN_PLAY%"=="1" goto :SKIP_WEB_START
echo [AAA] Starting Aurion Web (7070) in background...
start "" /b cmd /c ^"python -m http.server 7070 --bind 127.0.0.1 --directory aurion_web 1^>^"%LOGS%\web_7070.log^" 2^>^"%LOGS%\web_7070.err.log^"^"
:SKIP_WEB_START

echo.
echo [AAA] Open:
if "%AURION_SINGLE_ORIGIN_PLAY%"=="1" (
  echo   Game:   http://127.0.0.1:8098/
) else (
  echo   Web:    http://127.0.0.1:7070/
)
echo   Studio: http://127.0.0.1:8080/health
echo   Game:   http://127.0.0.1:8098/api/health
echo.
echo [AAA] Credentials (local demo):
echo   demo / demo
echo   admin / admin
echo.
echo [AAA] Logs:
echo   %LOGS%
echo.
echo [AAA] Stop:
echo   STOP_AAA_PORTAL.cmd  (kills listeners on 7070/8080/8098)
echo.
REM Auto-open browser (disable by setting AURION_NO_BROWSER=1)
if "%AURION_NO_BROWSER%"=="1" goto :SKIP_BROWSER
if "%AURION_SINGLE_ORIGIN_PLAY%"=="1" (
  start "" "http://127.0.0.1:8098/"
) else (
  start "" "http://127.0.0.1:7070/"
  REM Optionally open Game UI (disable by setting AURION_OPEN_GAME_UI=0)
  REM Default: do not auto-open extra tabs unless explicitly requested.
  if "%AURION_OPEN_GAME_UI%"=="1" start "" "http://127.0.0.1:8098/"
)
:SKIP_BROWSER

REM When invoked from AURION_START menu, we want to return to the menu immediately.
if /I "%~1"=="--no-pause" (
  endlocal
  exit /b 0
)

echo.
pause
endlocal
