@echo off
echo ============================================================
echo  Aurion Telegram Alpha Gate -- Patch 770
echo  (game flow + parity matrix + UI text + manual scenario)
echo ============================================================
python tools\telegram_alpha_gate_v1.py %*
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo  TELEGRAM_ALPHA_FAIL
    if not "%1"=="--no-pause" pause
    exit /b 1
)
echo.
echo  TELEGRAM_ALPHA_PASS
if not "%1"=="--no-pause" pause
