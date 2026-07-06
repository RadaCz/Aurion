@echo off

setlocal EnableExtensions



REM Optional args:
REM   %~1 = workdir
REM   %~2 = every_sec
REM If workdir is omitted, we default to a safe user-local folder.
set "WORKDIR=%~1"
if "%WORKDIR%"=="" (
  if "%AURION_DATA_DIR%"=="" (
    if not "%LOCALAPPDATA%"=="" (
      set "AURION_DATA_DIR=%LOCALAPPDATA%\Aurion\beta_data"
    ) else (
      set "AURION_DATA_DIR=%TEMP%\aurion_beta_data"
    )
  )
  set "WORKDIR=%AURION_DATA_DIR%\game_work"
)

set "EVERY=%~2"

if "%EVERY%"=="" set "EVERY=10"

REM Always run from repo root to avoid path-with-spaces quoting traps.
pushd "%~dp0..\.."

REM Guardrail: refuse/relocate repo-local workdir (repo_guard will fail otherwise).
for %%I in ("%cd%") do set "REPO_ABS=%%~fI"
for %%I in ("%WORKDIR%") do set "WORKDIR_ABS=%%~fI"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$repo=[IO.Path]::GetFullPath('%REPO_ABS%'); $wd=[IO.Path]::GetFullPath('%WORKDIR_ABS%'); if($wd.StartsWith($repo,[StringComparison]::OrdinalIgnoreCase)){exit 10}else{exit 0}" >nul
if "%errorlevel%"=="10" (
  if "%AURION_DATA_DIR%"=="" (
    if not "%LOCALAPPDATA%"=="" (
      set "AURION_DATA_DIR=%LOCALAPPDATA%\Aurion\beta_data"
    ) else (
      set "AURION_DATA_DIR=%TEMP%\aurion_beta_data"
    )
  )
  set "WORKDIR=%AURION_DATA_DIR%\game_work"
  echo [AURION] WARNING: repo-local WORKDIR detected; relocating stack workdir to:
  echo [AURION]   %WORKDIR%
)



if /I "%AURION_STACK_MODE%"=="VS1" (
  echo Starting Aurion Game stack (VS1): ticker + mini app
) else (
  echo Starting Aurion Game stack: ticker + bot + mini app
)

REM Pick a MiniApp port (default 8088) and ensure it is free.
set "MINIAPP_PORT=8088"
if not "%MINIAPP_PORT_OVERRIDE%"=="" set "MINIAPP_PORT=%MINIAPP_PORT_OVERRIDE%"
set "TRY_PORT=%MINIAPP_PORT%"
set "_PORTCHECK_OK=0"
:_check_port
set "_INUSE=0"

REM Prefer PowerShell port check; fallback to netstat if PowerShell is unavailable.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p=%TRY_PORT%; $inuse=$false; try { $c = Get-NetTCPConnection -State Listen -LocalPort $p -ErrorAction Stop; if($c){$inuse=$true} } catch { $inuse=$false }; if($inuse){exit 1}else{exit 0}" >nul 2>nul
if "%errorlevel%"=="9009" (
  for /f "tokens=*" %%L in ('netstat -ano ^| findstr /R /C:":%TRY_PORT% .*LISTENING"') do set "_INUSE=1"
) else (
  if not "%errorlevel%"=="0" set "_INUSE=1"
)

if "%_INUSE%"=="1" (
  set /a TRY_PORT=%TRY_PORT%+1
  if %TRY_PORT% GTR 8100 (
    echo [AURION] ERROR: Could not find a free MiniApp port in range %MINIAPP_PORT%-8100
    popd
    endlocal
    exit /b 2
  )
  goto _check_port
)
set "MINIAPP_PORT=%TRY_PORT%"

REM Ready file is written by the miniapp server after it successfully binds.
REM Unique ready file per run to avoid collisions across parallel instances.
set "MINIAPP_READY_FILE=%TEMP%\aurion_miniapp_ready_%MINIAPP_PORT%_%RANDOM%.txt"
if exist "%MINIAPP_READY_FILE%" del /f /q "%MINIAPP_READY_FILE%" >nul 2>nul

echo Workdir: %WORKDIR%

echo Every: %EVERY% sec

echo MiniApp: http://127.0.0.1:%MINIAPP_PORT%/

echo.

REM PROD hygiene: strict ticker must FAIL on corrupted input (no silent sanitize).
REM Dev runs can keep AURION_TICKER_STRICT unset.
set "AURION_TICKER_STRICT=1"



start "Aurion Ticker" cmd /k RUN_GAME_TICKER.cmd "%WORKDIR%" %EVERY%

if /I "%AURION_STACK_MODE%"=="VS1" (
  REM VS1: no Telegram bot window.
) else (
  start "Aurion Bot"    cmd /k RUN_TELEGRAM_BOT.cmd "%WORKDIR%"
)

set "MINIAPP_READY_FILE_OVERRIDE=%MINIAPP_READY_FILE%"
start "Aurion MiniApp" cmd /k RUN_MINI_APP.cmd %MINIAPP_PORT%
set "MINIAPP_READY_FILE_OVERRIDE="

REM Best-effort: wait briefly for the MiniApp to bind before opening a browser.
set "_WAIT=0"
:_wait_ready
if exist "%MINIAPP_READY_FILE%" goto _open_browser
set /a _WAIT=%_WAIT%+1
if %_WAIT% GEQ 30 goto _after_browser
ping -n 2 127.0.0.1 >nul
goto _wait_ready

:_open_browser
for /f "usebackq delims=" %%U in ("%MINIAPP_READY_FILE%") do set "MINIAPP_URL=%%U"
if not "%MINIAPP_URL%"=="" (
  start "" "%MINIAPP_URL%"
)

:_after_browser



echo Windows opened.

if /I "%AURION_STACK_MODE%"=="VS1" (
  REM VS1: do not block the launcher window.
) else (
  pause
)

popd

endlocal

