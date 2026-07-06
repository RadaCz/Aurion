@echo off
echo ============================================================
echo  Aurion Closed Alpha 1.1 Gate -- Patch 710
echo  (feedback intake, regression lock, reset, runbook,
echo   tester guide, known limitations, evidence dashboard)
echo ============================================================
python tools\closed_alpha_1_1_gate_v1.py %*
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo  CLOSED_ALPHA_1_1_FAIL
    if not "%1"=="--no-pause" pause
    exit /b 1
)
echo.
echo  CLOSED_ALPHA_1_1_PASS
if not "%1"=="--no-pause" pause
