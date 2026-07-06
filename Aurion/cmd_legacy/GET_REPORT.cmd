@echo off
setlocal DISABLEDELAYEDEXPANSION

REM GET_REPORT.cmd - Print supervisor log and oracle audit (last 50 lines)

set "WORK_ROOT=..\_aurion_work_root"
set "SUPERVISOR_LOG=%WORK_ROOT%\.aurion\logs\supervisor.log"
set "ORACLE_AUDIT=%WORK_ROOT%\.aurion\oracle\audit.jsonl"

echo ========================================
echo SUPERVISOR LOG (last 50 lines)
echo ========================================
if exist "%SUPERVISOR_LOG%" (
    powershell -Command "Get-Content '%SUPERVISOR_LOG%' -Tail 50"
) else (
    echo [INFO] Supervisor log not found: %SUPERVISOR_LOG%
)

echo.
echo ========================================
echo ORACLE AUDIT (last 50 lines)
echo ========================================
if exist "%ORACLE_AUDIT%" (
    powershell -Command "Get-Content '%ORACLE_AUDIT%' -Tail 50"
) else (
    echo [INFO] Oracle audit not found: %ORACLE_AUDIT%
)

exit /b 0
