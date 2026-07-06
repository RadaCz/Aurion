@echo off
setlocal enableextensions enabledelayedexpansion

REM Stop AAA portal services by killing listeners on known ports.
REM Ports:
REM   7070 - landing web
REM   8080 - studio api
REM   8098 - game api + ui

set "PIDS="

for %%P in (7070 8080 8098) do (
  for /f "tokens=5" %%A in ('netstat -ano ^| findstr /r /c:":%%P .*LISTENING"') do (
    set "PIDS=!PIDS! %%A"
  )
)

if "%PIDS%"=="" (
  echo [AAA] No LISTENING processes found on ports 7070/8080/8098.
  echo.
  pause
  exit /b 0
)

echo [AAA] Killing PIDs:%PIDS%
for %%K in (%PIDS%) do (
  REM /T ensures child processes are terminated.
  taskkill /PID %%K /T /F >nul 2>nul
)

echo [AAA] Done.
echo.
pause
endlocal
