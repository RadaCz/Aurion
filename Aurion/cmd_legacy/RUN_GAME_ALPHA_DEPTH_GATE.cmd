@echo off
echo ============================================================
echo  Aurion Game Alpha Depth Gate -- Patch 730
echo  (game loop gate + map/tutorial/balance/save-load/export +
echo   UX copy + journal + session docs)
echo ============================================================
python tools\game_alpha_depth_gate_v1.py %*
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo  GAME_ALPHA_DEPTH_FAIL
    if not "%1"=="--no-pause" pause
    exit /b 1
)
echo.
echo  GAME_ALPHA_DEPTH_PASS
if not "%1"=="--no-pause" pause
