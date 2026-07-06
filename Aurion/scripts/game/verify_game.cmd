@echo off
setlocal EnableExtensions EnableDelayedExpansion

REM =============================================================================
REM VERIFY_GAME.cmd
REM - Default (no args): verify game end-to-end and EXIT 0/1
REM - Logs to logs\verify_game_last.log
REM - On success: keep window briefly open (configurable) so double-click users can see PASS
REM =============================================================================

echo ============================================================
echo Aurion Game: VERIFY_GAME (Windows)  [GAME ONLY]
echo ============================================================
echo.

set "MODE=verify"
if /i "%~1"=="--run" (
  set "MODE=run"
  shift
)

if /i "%~1"=="--help" goto :HELP
if /i "%~1"=="-h" goto :HELP

set "WORKDIR=%~1"
set "PORT=%~2"
set "EVERY=%~3"
if "%PORT%"=="" set "PORT=8088"
if "%EVERY%"=="" set "EVERY=10"
REM Resolve workdir (MUST be outside repo). Caller may pass explicit workdir as arg1.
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
powershell -NoProfile -ExecutionPolicy Bypass -Command "$repo=[IO.Path]::GetFullPath('%cd%'); $wd=[IO.Path]::GetFullPath('%WORKDIR%'); if($wd.StartsWith($repo,[StringComparison]::OrdinalIgnoreCase)){exit 10}else{exit 0}" >nul
if "%errorlevel%"=="10" (
  echo [AURION] ERROR: WORKDIR must be outside repo root.
  echo [AURION] Repo:    %cd%
  echo [AURION] Workdir: %WORKDIR%
  exit /b 2
)

set "LOGDIR=logs"
if not exist "%LOGDIR%" mkdir "%LOGDIR%"
set "LOGFILE=%LOGDIR%\verify_game_last.log"

set "PY=python"
where py >nul 2>nul && set "PY=py -3"


echo Mode:    %MODE%
echo Workdir: %WORKDIR%
echo Log:     %LOGFILE%
echo.

> "%LOGFILE%" echo (Starting VERIFY_GAME) %DATE% %TIME%

set "STEP="

call :STEPLOG "[1/6] Create venv"
if not exist ".venv_game\Scripts\python.exe" (
  call :RUNTEE %PY% -m venv .venv_game
  if errorlevel 1 ( set "STEP=[1/6] Create venv" & goto :FAIL )
)

call :STEPLOG "[2/6] Activate venv"
call ".venv_game\Scripts\activate.bat" >> "%LOGFILE%" 2>&1
if errorlevel 1 ( set "STEP=[2/6] Activate venv" & goto :FAIL )

call :STEPLOG "[3/6] Install editable + test deps"
call :RUNTEE python -m pip install -q --upgrade pip
if errorlevel 1 ( set "STEP=[3/6] pip upgrade" & goto :FAIL )
call :RUNTEE python -m pip install -q -e .
if errorlevel 1 ( set "STEP=[3/6] pip install -e ." & goto :FAIL )
call :RUNTEE python -m pip install -q pytest pytest-cov anyio
if errorlevel 1 ( set "STEP=[3/6] install pytest deps" & goto :FAIL )

call :STEPLOG "[4/8] Release-gate subset (golden + strict + deterministic proof)"
call :RUNTEE python -m pytest -q ^
  tests/test_game_golden_baseline.py ^
  tests/test_ticker_strict_mode.py ^
  tests/test_tick_proof_hash_deterministic.py
if errorlevel 1 ( set "STEP=[4/8] Release-gate subset" & goto :FAIL )

call :STEPLOG "[5/8] Run GAME tests"
call :RUNTEE python -m pytest -q tests -k "game_"
if errorlevel 1 ( set "STEP=[5/8] Run GAME tests" & goto :FAIL )

call :STEPLOG "[6/8] Enforce GOLDEN baseline"
call :RUNTEE python .\tools\game_golden_baseline.py --seed 1 --ticks 60 --check
if errorlevel 1 ( set "STEP=[6/8] Enforce GOLDEN baseline" & goto :FAIL )

call :STEPLOG "[7/8] Tick once"
call :RUNTEE python .\tools\game_tick_runner.py "%WORKDIR%" --init --ticks 1
if errorlevel 1 ( set "STEP=[7/8] Tick once" & goto :FAIL )

call :STEPLOG "[8/8] Verify proof"
call :RUNTEE python .\tools\verify_runtime_proof.py --auto --workdir "%WORKDIR%"
if errorlevel 1 ( set "STEP=[8/8] Verify proof" & goto :FAIL )

echo.
echo ============================================================
echo VERIFY_GAME PASS
echo ============================================================
echo.
>> "%LOGFILE%" echo PASS %DATE% %TIME%

REM Keep window visible for double-click runs, but allow disabling:
REM   set AURION_VERIFY_WAIT=0  (no wait)
REM   set AURION_VERIFY_WAIT=10 (seconds)
set "WAIT=%AURION_VERIFY_WAIT%"
if "%WAIT%"=="" set "WAIT=10"

if not "%WAIT%"=="0" (
  echo Closing in %WAIT%s... (set AURION_VERIFY_WAIT=0 to disable)
  timeout /t %WAIT% >nul
)

exit /b 0

:FAIL
echo.
echo ============================================================
echo VERIFY_GAME FAIL at: %STEP%
echo ============================================================
echo.
echo (See log) %LOGFILE%
echo.
>> "%LOGFILE%" echo FAIL at %STEP%  %DATE% %TIME%

REM Print last ~80 lines of the log (best-effort)
powershell -NoProfile -Command "if (Test-Path '%LOGFILE%') { Get-Content '%LOGFILE%' -Tail 80 }" 2>nul

echo.
echo Window kept open because verify failed.
echo Press any key to close...
pause >nul
exit /b 1

:STEPLOG
echo %~1
>> "%LOGFILE%" echo %~1
goto :eof

:RUNTEE
REM Runs a command, tees stdout/stderr to console and logfile, preserves exit code.
set "CMDLINE=%*"

powershell -NoProfile -Command ^
  "& { cmd.exe /c \"(%CMDLINE%) 2>&1\" | Tee-Object -FilePath \"%LOGFILE%\" -Append; exit $LASTEXITCODE }"

exit /b %errorlevel%

:HELP
echo Usage:
echo   %~nx0 [--run] [game_workdir] [miniapp_port] [tick_every_sec]
echo Examples:
echo   %~nx0
echo   %~nx0 game_work
echo   %~nx0 --run game_work 8088 10
exit /b 0
