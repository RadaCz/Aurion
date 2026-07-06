@echo off
REM Aurion — Game API playtest 60s contract
REM Runs the full HTTP player loop (health, new player, profile, map, travel,
REM dungeon_enter, export) against a fresh local ephemeral server.
REM No Playwright. Pure HTTP.
REM
REM Usage:
REM   RUN_PLAYTEST_60S_CONTRACT.cmd
REM   RUN_PLAYTEST_60S_CONTRACT.cmd --reset-workdir
REM   RUN_PLAYTEST_60S_CONTRACT.cmd --base-url http://localhost:8080

setlocal

set SCRIPT_DIR=%~dp0
cd /d "%SCRIPT_DIR%"

python tools\game_api_playtest_60s_contract_v1.py %*
set EXIT_CODE=%ERRORLEVEL%

if %EXIT_CODE% EQU 0 (
    echo [PLAYTEST_60S] PASS
) else (
    echo [PLAYTEST_60S] FAIL - exit code %EXIT_CODE%
)

exit /b %EXIT_CODE%
