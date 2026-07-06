@echo off
setlocal enableextensions

REM Aurion Closed Alpha Candidate Gate (Windows)
REM Sequence: manifest verify -> beta matrix -> product demo -> reset -> product demo again -> evidence pack
REM Final verdict: CLOSED_ALPHA_CANDIDATE_PASS or CLOSED_ALPHA_CANDIDATE_FAIL
REM
REM Usage:
REM   RUN_CLOSED_ALPHA_GATE.cmd
REM   RUN_CLOSED_ALPHA_GATE.cmd --no-pause

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

echo.
echo [AURION] Running Closed Alpha Candidate Gate...
echo.

python "%ROOT%\tools\closed_alpha_gate_v1.py" %*
set "EXIT=%ERRORLEVEL%"

echo.
if "%EXIT%"=="0" (
    echo [AURION] Result: CLOSED_ALPHA_CANDIDATE_PASS
) else if "%EXIT%"=="1" (
    echo [AURION] Result: CLOSED_ALPHA_CANDIDATE_FAIL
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
