@echo off
setlocal

REM Open Beta AUTO 60s gate: beta/start + onboarding/advance(AUTO) must produce a battle report + replay within 30 ticks.

set PYTHONUTF8=1

python -m tools.verify.beta_auto60s_gate %*
if errorlevel 1 exit /b %errorlevel%

echo [AURION][VERIFY_BETA_AUTO60][OK]
exit /b 0
