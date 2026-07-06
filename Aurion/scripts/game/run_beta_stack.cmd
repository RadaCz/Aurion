@echo off
setlocal

REM Aurion Beta Stack: Game API + Studio + Telegram Bot + Mini App

REM Single-source-of-truth for beta work dirs
REM IMPORTANT: Workdirs MUST live outside repo root (repo_guard).
REM Default to a user-local folder that survives restarts.
if "%AURION_DATA_DIR%"=="" (
  if not "%LOCALAPPDATA%"=="" (
    set "AURION_DATA_DIR=%LOCALAPPDATA%\Aurion\beta_data"
  ) else (
    set "AURION_DATA_DIR=%TEMP%\aurion_beta_data"
  )
)

REM If caller set AURION_DATA_DIR to a repo-relative path (common mistake), force it outside repo.
for %%I in ("%~dp0..\..") do set "REPO_ABS=%%~fI"
for %%I in ("%AURION_DATA_DIR%") do set "DATA_ABS=%%~fI"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$repo=[IO.Path]::GetFullPath('%REPO_ABS%'); $dd=[IO.Path]::GetFullPath('%DATA_ABS%'); if($dd.StartsWith($repo,[StringComparison]::OrdinalIgnoreCase)){exit 10}else{exit 0}" >nul
if "%errorlevel%"=="10" (
  if not "%LOCALAPPDATA%"=="" (
    set "AURION_DATA_DIR=%LOCALAPPDATA%\Aurion\beta_data"
  ) else (
    set "AURION_DATA_DIR=%TEMP%\aurion_beta_data"
  )
)
set "GAME_WORKDIR=%AURION_DATA_DIR%\game_work"

REM Auth mode:
REM - Default DEV stack: allow localhost no-auth / spoof (MiniApp opened in browser).
REM - If you want strict Telegram initData, set AURION_REQUIRE_TG_INITDATA=1 before running.
if "%AURION_REQUIRE_TG_INITDATA%"=="" set "AURION_REQUIRE_TG_INITDATA=0"

if "%AURION_REQUIRE_TG_INITDATA%"=="1" (
  if "%TELEGRAM_BOT_TOKEN%"=="" (
    echo [AURION] ERROR: TELEGRAM_BOT_TOKEN missing but AURION_REQUIRE_TG_INITDATA=1
    echo [AURION] Put TELEGRAM_BOT_TOKEN into .env (repo root) or set it in your shell.
    exit /b 2
  )
)


REM Ports as env (single source of truth)
set "GAME_API_PORT=8098"
set "MINIAPP_PORT=8088"

REM Auto-ticker interval (expeditions travel without manual ticking)
set "TICK_INTERVAL_SECONDS=2"

if "%TELEGRAM_BOT_TOKEN%"=="" echo NOTE: TELEGRAM_BOT_TOKEN missing (bot will fail).

echo Game API: http://127.0.0.1:%GAME_API_PORT%/api/health
echo MiniApp:  http://127.0.0.1:%MINIAPP_PORT%/

start "Game API" cmd /k RUN_GAME_API.cmd
start "Ticker"   cmd /k RUN_GAME_TICKER.cmd "%GAME_WORKDIR%" %TICK_INTERVAL_SECONDS%
start "Studio"   cmd /k RUN_STUDIO.cmd
start "Bot"      cmd /k RUN_TELEGRAM_BOT.cmd "%GAME_WORKDIR%"
start "MiniApp"  cmd /k RUN_MINI_APP.cmd %MINIAPP_PORT%

echo Started beta stack windows.
