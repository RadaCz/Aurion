@echo off
setlocal EnableExtensions

set "SCRIPT_DIR=%~dp0"
set "REPO=%SCRIPT_DIR%..\.."
for %%I in ("%REPO%") do set "REPO_ABS=%%~fI"
pushd "%REPO_ABS%" >nul

REM Choose python runner.
set "PY_EXE="
set "PY_ARGS="
set "PY_VENV=%REPO_ABS%\.venv\Scripts\python.exe"
if exist "%PY_VENV%" (
  set "PY_EXE=%PY_VENV%"
) else (
  where py >nul 2>nul
  if "%errorlevel%"=="0" (
    set "PY_EXE=py"
    set "PY_ARGS=-3"
  ) else (
    where python >nul 2>nul
    if "%errorlevel%"=="0" (
      set "PY_EXE=python"
    )
  )
)

if "%PY_EXE%"=="" (
  echo [AURION] ERROR: Python not found.
  popd >nul
  exit /b 2
)

REM Ensure Telegram deps (python-telegram-bot) are installed in current interpreter.
"%PY_EXE%" -c "import telegram" >nul 2>nul
if not "%errorlevel%"=="0" (
  echo Telegram deps missing. Installing python-telegram-bot...
  "%PY_EXE%" -m pip install --disable-pip-version-check --no-warn-script-location python-telegram-bot
)

set "WORKDIR=%~1"
if "%WORKDIR%"=="" (
  if not "%GAME_WORKDIR%"=="" (
    set "WORKDIR=%GAME_WORKDIR%"
  ) else (
    if not "%AURION_DATA_DIR%"=="" (
      set "WORKDIR=%AURION_DATA_DIR%\game_work"
    ) else (
      set "WORKDIR=%TEMP%\aurion_game_work"
    )
  )
)

REM Guard: refuse repo-local workdir.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$repo=[IO.Path]::GetFullPath('%REPO_ABS%'); $wd=[IO.Path]::GetFullPath('%WORKDIR%'); if($wd.StartsWith($repo,[StringComparison]::OrdinalIgnoreCase)){exit 10}else{exit 0}" >nul
if "%errorlevel%"=="10" (
  echo [AURION] ERROR: WORKDIR must be outside repo root.
  echo [AURION] Repo:    %REPO_ABS%
  echo [AURION] Workdir: %WORKDIR%
  popd >nul
  exit /b 2
)

if "%TELEGRAM_BOT_TOKEN%"=="" (
  echo FAIL: TELEGRAM_BOT_TOKEN is missing.
  echo PowerShell example:
  echo   $env:TELEGRAM_BOT_TOKEN="xxxxx"
  echo   .\%~nx0 %WORKDIR%
  echo.
  pause
  popd >nul
  exit /b 1
)

echo Starting Telegram bot...
echo   Workdir: %WORKDIR%

REM Validate deps quickly (best-effort)
if "%PY_ARGS%"=="" (
  "%PY_EXE%" -c "import telegram" >nul 2>&1
) else (
  "%PY_EXE%" %PY_ARGS% -c "import telegram" >nul 2>&1
)
if errorlevel 1 (
  echo.
  echo Telegram deps missing.
  echo Install:
  if "%PY_ARGS%"=="" (
    echo   %PY_EXE% -m pip install python-telegram-bot
  ) else (
    echo   %PY_EXE% %PY_ARGS% -m pip install python-telegram-bot
  )
  echo.
  pause
  popd >nul
  exit /b 1
)

if "%PY_ARGS%"=="" (
  "%PY_EXE%" -m clients.telegram_bot.bot --workdir "%WORKDIR%"
) else (
  "%PY_EXE%" %PY_ARGS% -m clients.telegram_bot.bot --workdir "%WORKDIR%"
)
set "EC=%errorlevel%"

echo.
if not "%EC%"=="0" (
  echo Bot exited with code %EC%.
  pause
  popd >nul
  exit /b %EC%
)

popd >nul
endlocal
exit /b 0
