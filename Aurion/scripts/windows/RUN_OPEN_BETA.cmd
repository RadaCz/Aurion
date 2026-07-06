@echo off
setlocal EnableExtensions
pushd "%~dp0"

call ..\common\load_env.cmd

REM ============================================================
REM Aurion OPEN BETA (Windows, one command)
REM ============================================================
REM Starts the full stack:
REM   Game API    : http://127.0.0.1:8098/api/health
REM   Mini App UI : http://127.0.0.1:8088/
REM
REM Required env:
REM   TELEGRAM_BOT_TOKEN=<your_bot_token>
REM
REM Telegram localhost note:
REM   In Telegram Mini Apps test environment you can use HTTP and IP links.
REM   In production Telegram requires HTTPS.
REM
REM Hard settings for Open Beta:
set "AURION_DEV_MODE=0"
set "AURION_REQUIRE_TG_INITDATA=1"

call ..\..\ENV_CHECK.cmd open_beta
if not "%errorlevel%"=="0" (
  popd
  endlocal
  exit /b %errorlevel%
)


REM Single source of truth for data dir (outside repo):
if "%AURION_DATA_DIR%"=="" (
  if not "%LOCALAPPDATA%"=="" (
    set "AURION_DATA_DIR=%LOCALAPPDATA%\Aurion\open_beta_data"
  ) else (
    set "AURION_DATA_DIR=%TEMP%\aurion_open_beta_data"
  )
)

echo [AURION] OPEN BETA DATA DIR: %AURION_DATA_DIR%
echo [AURION] Game API will run on: http://127.0.0.1:8098/
echo [AURION] Mini App UI will run on: http://127.0.0.1:8088/
echo.

call ..\..\RUN.cmd beta
set "EC=%errorlevel%"

popd
endlocal
exit /b %EC%
