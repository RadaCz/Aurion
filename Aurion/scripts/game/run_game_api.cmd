@echo off
setlocal EnableExtensions

REM Robust Game API runner for Windows.
REM - Works even when started in a new CMD window (no activated venv required).
REM - Never passes workdir as a positional argument (service.py expects --workdir).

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
  echo [AURION] Install Python 3.10+ or ensure 'py'/'python' is available.
  popd >nul
  exit /b 2
)

REM Resolve workdir (MUST be outside repo). Caller may provide --workdir explicitly.
set "WORKDIR=%GAME_WORKDIR%"
if "%WORKDIR%"=="" (
  if not "%AURION_DATA_DIR%"=="" (
    set "WORKDIR=%AURION_DATA_DIR%\game_work"
  ) else (
    set "WORKDIR=%TEMP%\aurion_game_work"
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

set "PORT=%GAME_API_PORT%"
if "%PORT%"=="" set "PORT=8098"

REM Serve Web UI (Telegram Mini App static) on the SAME origin (8098) to avoid CORS failures.
REM Allow override by passing --web-root explicitly.
set "DEFAULT_WEB_ROOT=%REPO_ABS%\clients\game_api\web_ui"
echo %* | findstr /I "--web-root" >nul
if "%errorlevel%"=="0" (
  set "WEB_ROOT_ARG="
) else (
  set "WEB_ROOT_ARG=--web-root \"%DEFAULT_WEB_ROOT%\""
)

REM If caller already provided --workdir, do not add another.
set "ARG1=%~1"
if /I "%ARG1%"=="--workdir" (
  if "%PY_ARGS%"=="" (
    "%PY_EXE%" -m clients.game_api.service --port "%PORT%" %WEB_ROOT_ARG% %*
  ) else (
    "%PY_EXE%" %PY_ARGS% -m clients.game_api.service --port "%PORT%" %WEB_ROOT_ARG% %*
  )
) else (
  if "%PY_ARGS%"=="" (
    "%PY_EXE%" -m clients.game_api.service --workdir "%WORKDIR%" --port "%PORT%" %WEB_ROOT_ARG% %*
  ) else (
    "%PY_EXE%" %PY_ARGS% -m clients.game_api.service --workdir "%WORKDIR%" --port "%PORT%" %WEB_ROOT_ARG% %*
  )
)

set "EC=%errorlevel%"
popd >nul
exit /b %EC%
