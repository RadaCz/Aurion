@echo off
setlocal

REM A1111 Promptbook Nightly Run
REM Usage: tools\sd\nightly.cmd [run_id]
REM Example: tools\sd\nightly.cmd nightly_001

set "SCRIPT_DIR=%~dp0"
set "REPO=%SCRIPT_DIR%..\.."
for %%I in ("%REPO%") do set "REPO_ABS=%%~fI"
pushd "%REPO_ABS%" >nul

if "%~1"=="" (
    for /f "tokens=2 delims==" %%I in ('wmic os get localdatetime /value') do set datetime=%%I
    set "RUN_ID=nightly_%datetime:~0,8%_%datetime:~8,4%"
) else (
    set "RUN_ID=%~1"
)

set "PY=C:\Users\Rada\AppData\Local\Programs\Python\Python310\python.exe"

echo [NIGHTLY] Starting nightly asset generation run
echo [NIGHTLY] Run ID: %RUN_ID%
echo.

echo [STEP 1] Running promptbook generator...
"%PY%" tools\sd\run_promptbook.py --run-id %RUN_ID% --categories icons_pixel,units_pixel,monsters_pixel,items_pixel,tiles_pixel,buildings,portraits,ui_panels,dungeon_backgrounds --seed-base 200000
set "RC1=%ERRORLEVEL%"

if "%RC1%" neq "0" (
    echo [ERROR] Promptbook generation failed (exit code: %RC1%)
    popd >nul
    exit /b %RC1%
)

echo.
echo [STEP 2] Importing assets into game...
"%PY%" tools\sd\import_run.py --run-id %RUN_ID%
set "RC2=%ERRORLEVEL%"

if "%RC2%" neq "0" (
    echo [WARN] Import completed with warnings (exit code: %RC2%)
)

echo.
echo [NIGHTLY] Nightly run completed: %RUN_ID%

popd >nul
exit /b %RC2%
