@echo off
echo ============================================================
echo  Aurion Studio SaaS Matrix -- Patch 671
echo ============================================================
python tools\studio_saas_matrix_v1.py %*
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo  STUDIO_SAAS_MATRIX_FAIL
    if not "%1"=="--no-pause" pause
    exit /b 1
)
echo.
echo  STUDIO_SAAS_MATRIX_PASS
if not "%1"=="--no-pause" pause
