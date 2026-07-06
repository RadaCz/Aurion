@echo off
echo ============================================================
echo  AURION -- OPUS 4.8 CLOSED ALPHA COMPLETE -- Patch 800
echo  Master gate: Open Beta Candidate + manifest + clean pack
echo  + regression lock + release artifacts
echo ------------------------------------------------------------
echo  NOTE: run "python -m pytest -n auto" separately for the
echo  full green test gate (a gate tool must not run the suite).
echo ============================================================
python tools\opus_4_8_closed_alpha_complete_v1.py %*
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo  OPUS_4_8_CLOSED_ALPHA_INCOMPLETE
    if not "%1"=="--no-pause" pause
    exit /b 1
)
echo.
echo  OPUS_4_8_CLOSED_ALPHA_COMPLETE
if not "%1"=="--no-pause" pause
