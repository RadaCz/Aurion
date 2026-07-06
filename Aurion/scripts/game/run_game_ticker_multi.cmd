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

REM Base dir default.
set "BASE_DIR=%~1"
if "%BASE_DIR%"=="" (
  if "%AURION_DATA_DIR%"=="" (
    if not "%LOCALAPPDATA%"=="" (
      set "AURION_DATA_DIR=%LOCALAPPDATA%\Aurion\beta_data"
    ) else (
      set "AURION_DATA_DIR=%TEMP%\aurion_beta_data"
    )
  )
  set "BASE_DIR=%AURION_DATA_DIR%"
)

if not exist "%BASE_DIR%" mkdir "%BASE_DIR%" >nul 2>nul

echo Aurion Game: starting TICKER_MULTI
echo   Base dir: %BASE_DIR%
echo.

if "%PY_ARGS%"=="" (
  "%PY_EXE%" -m clients.ticker.ticker_multi_service --base-dir "%BASE_DIR%"
) else (
  "%PY_EXE%" %PY_ARGS% -m clients.ticker.ticker_multi_service --base-dir "%BASE_DIR%"
)
set "EC=%errorlevel%"

if not "%EC%"=="0" (
  echo.
  echo Ticker multi exited with code %EC%.
  pause
  popd >nul
  exit /b %EC%
)

popd >nul
exit /b 0
