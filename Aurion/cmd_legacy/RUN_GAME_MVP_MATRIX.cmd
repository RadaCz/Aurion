@echo off
echo ============================================================
echo  Aurion Game MVP Matrix -- Patch 650
echo ============================================================
python tools\game_mvp_matrix_v1.py %*
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo  GAME_MVP_MATRIX_FAIL
    if not "%1"=="--no-pause" pause
    exit /b 1
)
echo.
echo  GAME_MVP_MATRIX_PASS
if not "%1"=="--no-pause" pause
