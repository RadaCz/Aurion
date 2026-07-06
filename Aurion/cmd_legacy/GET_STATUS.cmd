@echo off
setlocal DISABLEDELAYEDEXPANSION

REM GET_STATUS.cmd - Print stack_status.json

set "WORK_ROOT=..\_aurion_work_root"
set "STATUS_FILE=%WORK_ROOT%\.aurion\status\stack_status.json"

if not exist "%STATUS_FILE%" (
    echo [ERROR] Status file not found: %STATUS_FILE%
    exit /b 1
)

type "%STATUS_FILE%"
exit /b %ERRORLEVEL%
