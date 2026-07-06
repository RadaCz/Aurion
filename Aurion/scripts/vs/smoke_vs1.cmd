@echo off

REM One-command smoke for Aurion Vertical Slice (VS1).
REM Creates/ensures workdir, enables VS1, runs deterministic demo loop.

setlocal EnableExtensions

set "WORKDIR=%~1"

if "%WORKDIR%"=="" (
  if "%AURION_DATA_DIR%"=="" (
    if not "%LOCALAPPDATA%"=="" (
      set "AURION_DATA_DIR=%LOCALAPPDATA%\Aurion\beta_data"
    ) else (
      set "AURION_DATA_DIR=%TEMP%\aurion_beta_data"
    )
  )
  set "WORKDIR=%AURION_DATA_DIR%\game_work_vs1_smoke"
)

REM Always use a fresh folder so smoke does not short-circuit on previous reports.
if exist "%WORKDIR%" (
  rmdir /s /q "%WORKDIR%" >nul 2>nul
)

pushd "%~dp0\..\.."

REM Choose python runner (same logic as scripts/game/run_game_api.cmd)
set "PY_EXE="
set "PY_ARGS="
set "PY_VENV=%~dp0.venv\Scripts\python.exe"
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
  popd
  exit /b 2
)

if "%PY_ARGS%"=="" (
  "%PY_EXE%" -m tools.smoke_vs1 --workdir "%WORKDIR%"
) else (
  "%PY_EXE%" %PY_ARGS% -m tools.smoke_vs1 --workdir "%WORKDIR%"
)

set "EC=%errorlevel%"
popd
exit /b %EC%
