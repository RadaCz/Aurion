@echo off
echo ============================================================
echo  Aurion Studio Alpha Gate -- Patch 745
echo  (product matrix: catalog/order/validation/qa/payment/admin
echo   + saas journey + evidence pack)
echo ============================================================
python tools\studio_alpha_gate_v1.py %*
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo  STUDIO_ALPHA_FAIL
    if not "%1"=="--no-pause" pause
    exit /b 1
)
echo.
echo  STUDIO_ALPHA_PASS
if not "%1"=="--no-pause" pause
