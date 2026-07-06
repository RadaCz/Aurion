@echo off
setlocal EnableExtensions

REM =============================================================================
REM VERIFY_BETA.cmd
REM - Runs: full pytest + VERIFY_GAME + smoke tests + assets manifest validation
REM - Logs to logs\verify_beta_last.log
REM - On failure: prints last log lines and keeps window open (double-click friendly)
REM =============================================================================

set "ROOT=%~dp0..\.."

set "LOGDIR=%ROOT%\logs"
if not exist "%LOGDIR%" mkdir "%LOGDIR%"
set "LOGFILE=%LOGDIR%\verify_beta_last.log"

> "%LOGFILE%" echo (Starting VERIFY_BETA) %DATE% %TIME%

REM Disable VERIFY_GAME's post-PASS wait when running inside the beta pipeline.
set "AURION_VERIFY_WAIT=0"

REM Determinism guard: make Python hash iteration stable across runs (Windows default is randomized).
REM This prevents flaky ordering when any code uses set/dict iteration to build lists.
set "PYTHONHASHSEED=0"

set "PYEXE=%ROOT%\.venv\Scripts\python.exe"
set "PYARGS="
if exist "%PYEXE%" goto :PY_OK
where py >nul 2>nul && (set "PYEXE=py" & set "PYARGS=-3") || (set "PYEXE=python" & set "PYARGS=")
:PY_OK


echo [1/7] pytest
"%PYEXE%" %PYARGS% -m pytest -q >> "%LOGFILE%" 2>&1
if errorlevel 1 ( set "STEP=[1/7] pytest" & goto :FAIL )

echo [2/7] verify game
call VERIFY_GAME.cmd >> "%LOGFILE%" 2>&1
if errorlevel 1 ( set "STEP=[2/7] verify game" & goto :FAIL )

set "PYEXE=%ROOT%\.venv_game\Scripts\python.exe"
set "PYARGS="
if exist "%PYEXE%" goto :PY_OK
where py >nul 2>nul && (set "PYEXE=py" & set "PYARGS=-3") || (set "PYEXE=python" & set "PYARGS=")
:PY_OK


echo [3/7] smoke game_api expedition
"%PYEXE%" %PYARGS% -m pytest -q tests/test_game_api_expedition_smoke.py >> "%LOGFILE%" 2>&1
if errorlevel 1 ( set "STEP=[3/7] expedition smoke" & goto :FAIL )

echo [4/7] telegram initData verify
"%PYEXE%" %PYARGS% -m pytest -q tests/test_telegram_init_data_verify.py >> "%LOGFILE%" 2>&1
if errorlevel 1 ( set "STEP=[4/7] initData verify" & goto :FAIL )

echo [5/7] initData required smoke
"%PYEXE%" %PYARGS% -m pytest -q tests/test_game_api_initdata_required.py >> "%LOGFILE%" 2>&1
if errorlevel 1 ( set "STEP=[5/7] initData required smoke" & goto :FAIL )

echo [6/7] dedupe smoke
"%PYEXE%" %PYARGS% -m pytest -q tests/test_game_api_dedupe_smoke.py >> "%LOGFILE%" 2>&1
if errorlevel 1 ( set "STEP=[6/7] dedupe smoke" & goto :FAIL )

echo [x] validate assets manifest
"%PYEXE%" %PYARGS% tools/validate_assets_manifest.py >> "%LOGFILE%" 2>&1
if errorlevel 1 ( set "STEP=[x] validate assets manifest" & goto :FAIL )

echo [7/7] PASS
>> "%LOGFILE%" echo PASS %DATE% %TIME%
exit /b 0

:FAIL
echo.
echo ============================================================
echo VERIFY_BETA FAIL at: %STEP%
echo ============================================================
echo.
echo (See log) %LOGFILE%
echo.
>> "%LOGFILE%" echo FAIL at %STEP%  %DATE% %TIME%

REM Print last ~120 lines of log (best-effort)
powershell -NoProfile -Command "if (Test-Path '%LOGFILE%') { Get-Content '%LOGFILE%' -Tail 120 }" 2>nul

echo.
echo Window kept open because verify failed.
echo Press any key to close...
pause >nul
exit /b 1
