@echo off
setlocal
REM LAN mode: binds API/Web UI to 0.0.0.0 so other devices on LAN can access it.
REM WARNING: do not expose to public internet without real auth.

REM Default workdir for web testing (can be overridden by env GAME_WORKDIR)
REM IMPORTANT: runtime workdir MUST be outside repo (repo_guard).
if "%GAME_WORKDIR%"=="" (
  if not "%AURION_DATA_DIR%"=="" (
    set "GAME_WORKDIR=%AURION_DATA_DIR%\game_work"
  ) else (
    set "GAME_WORKDIR=%TEMP%\aurion_game_work"
  )
)

REM Default ticker interval for faster iteration (can be overridden by env TICK_INTERVAL_SECONDS)
if "%TICK_INTERVAL_SECONDS%"=="" set "TICK_INTERVAL_SECONDS=2"

echo [AURION] Starting Game API (LAN)...
start "AURION_GAME_API" cmd /k call RUN_GAME_API.cmd --workdir "%GAME_WORKDIR%" --host 0.0.0.0 --web-root clients\game_api\web_ui

echo [AURION] Starting Game Ticker...
start "AURION_GAME_TICKER" cmd /k call RUN_GAME_TICKER.cmd "%GAME_WORKDIR%" %TICK_INTERVAL_SECONDS%

echo [AURION] Open from this PC: http://127.0.0.1:8098/
echo [AURION] Open from LAN device: http://<YOUR_PC_IP>:8098/

REM Auto-open browser (can be disabled via AURION_AUTO_OPEN=0)
if "%AURION_AUTO_OPEN%"=="0" goto :eof
start "" "http://127.0.0.1:8098/"
