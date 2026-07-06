@echo off
echo ============================================================
echo  Aurion Game Loop Gate -- Patch 720
echo  village -> research -> crafting -> squad -> hero
echo  -> dungeon -> pvp -> map guidance
echo ============================================================
python tools\game_loop_gate_v1.py %*
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo  GAME_LOOP_GATE_FAIL
    if not "%1"=="--no-pause" pause
    exit /b 1
)
echo.
echo  GAME_LOOP_GATE_PASS
if not "%1"=="--no-pause" pause
