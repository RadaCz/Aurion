@echo off
setlocal EnableExtensions
set "PYTHONHASHSEED=0"

REM Public beta-stack health gate (bind services to 0.0.0.0).
REM NOTE: You must open the ports in firewall/security group.

python -m tools.verify.beta_health_gate --host 0.0.0.0 %*
exit /b %ERRORLEVEL%
