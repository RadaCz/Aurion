@echo off
echo ============================================================
echo  Aurion Unified Product Alpha Gate -- Patch 760
echo  Game Alpha Depth + Studio Alpha + Cockpit + Proof Registry
echo  + Portal no-dead-link + Known Limitations sync + metadata
echo ============================================================
python tools\unified_product_alpha_gate_v1.py %*
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo  UNIFIED_PRODUCT_ALPHA_FAIL
    if not "%1"=="--no-pause" pause
    exit /b 1
)
echo.
echo  UNIFIED_PRODUCT_ALPHA_PASS
if not "%1"=="--no-pause" pause
