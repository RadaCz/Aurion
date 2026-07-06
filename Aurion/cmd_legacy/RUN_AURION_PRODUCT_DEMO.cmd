@echo off
setlocal enableextensions

REM Aurion Unified Product Demo (Windows)
REM Runs the full Game + Studio + Portal product journey and prints AURION_PRODUCT_DEMO_PASS.
REM
REM Usage:
REM   RUN_AURION_PRODUCT_DEMO.cmd
REM   RUN_AURION_PRODUCT_DEMO.cmd --workdir <path> --report <path>

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

echo.
echo [AURION] Running Unified Product Demo...
echo.

python "%ROOT%\tools\unified_product_demo_v1.py" %*
set "EXIT=%ERRORLEVEL%"

echo.
if "%EXIT%"=="0" (
    echo [AURION] Result: AURION_PRODUCT_DEMO_PASS
) else if "%EXIT%"=="1" (
    echo [AURION] Result: AURION_PRODUCT_DEMO_FAIL
) else (
    echo [AURION] Result: EXCEPTION (exit %EXIT%)
)
echo.

if /I "%~1"=="--no-pause" (
    endlocal
    exit /b %EXIT%
)

pause
endlocal
exit /b %EXIT%
