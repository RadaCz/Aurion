@echo off
echo ============================================================
echo  Aurion Open Beta Candidate Gate -- Patch 790
echo  (unified product + telegram + security audit +
echo   no-financial-promise + demo mode + open beta docs)
echo ============================================================
python tools\open_beta_candidate_gate_v1.py %*
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo  OPEN_BETA_CANDIDATE_FAIL
    if not "%1"=="--no-pause" pause
    exit /b 1
)
echo.
echo  OPEN_BETA_CANDIDATE_PASS
if not "%1"=="--no-pause" pause
