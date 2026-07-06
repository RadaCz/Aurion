@echo off
setlocal EnableExtensions
set "PYTHONHASHSEED=0"

REM Headless beta-stack health gate (fail-closed).
python -m tools.verify.beta_health_gate %*
exit /b %ERRORLEVEL%
