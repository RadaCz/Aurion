@echo off
REM Aurion — Unified Product Journey Contract v1
REM
REM Orchestrates Game API + Studio as one vertical product journey:
REM   game_health → studio_health → new_player → tick → profile → map →
REM   game_export → studio_catalog → studio_order_create →
REM   studio_orders_status → studio_order_verify → journey_proof
REM
REM No Playwright. Pure HTTP. Two ephemeral local servers (port=0).
REM
REM Usage:
REM   RUN_PRODUCT_JOURNEY_CONTRACT.cmd
REM   RUN_PRODUCT_JOURNEY_CONTRACT.cmd --reset-workdirs
REM   RUN_PRODUCT_JOURNEY_CONTRACT.cmd --game-url http://localhost:8080 --studio-url http://localhost:8081

setlocal
cd /d "%~dp0"

python tools\unified_product_journey_contract_v1.py --reset-workdirs %*
set EXIT_CODE=%ERRORLEVEL%

if %EXIT_CODE% EQU 0 (
    echo [JOURNEY] PASS
) else (
    echo [JOURNEY] FAIL - exit code %EXIT_CODE%
)

exit /b %EXIT_CODE%
