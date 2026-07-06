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

set "PORT=%~1"
if "%PORT%"=="" set "PORT=%MINIAPP_PORT%"
if "%PORT%"=="" set "PORT=8088"

REM If the requested port is busy, bump until we find a free one.
set "TRY_PORT=%PORT%"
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
    echo [AURION] ERROR: Could not find a free MiniApp port in range %PORT%-8100
    popd >nul
    exit /b 2
  )
  goto _check_port
)
set "PORT=%TRY_PORT%"

REM Ready file lets the launcher know the server is actually bound.
REM If the stack launcher provided an override, use it.
set "READY_FILE=%MINIAPP_READY_FILE_OVERRIDE%"
if "%READY_FILE%"=="" set "READY_FILE=%TEMP%\aurion_miniapp_ready_%PORT%_%RANDOM%.txt"
if exist "%READY_FILE%" del /f /q "%READY_FILE%" >nul 2>nul

echo Aurion Game: starting MINI APP DEV SERVER
echo   URL: http://127.0.0.1:%PORT%/
echo   READY: %READY_FILE%
echo.

if "%PY_ARGS%"=="" (
  "%PY_EXE%" -m clients.telegram_mini_app.serve --port %PORT% --ready-file "%READY_FILE%"
) else (
  "%PY_EXE%" %PY_ARGS% -m clients.telegram_mini_app.serve --port %PORT% --ready-file "%READY_FILE%"
)
set "EC=%errorlevel%"

echo.
if not "%EC%"=="0" (
  echo Mini app server exited with code %EC%.
  pause
  popd >nul
  exit /b %EC%
)

popd >nul
endlocal
exit /b 0
