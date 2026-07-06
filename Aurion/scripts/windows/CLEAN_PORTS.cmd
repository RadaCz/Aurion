@echo off
setlocal EnableExtensions EnableDelayedExpansion

REM Kill python processes and free common Aurion ports.
REM Override ports with AURION_PORTS="8098 8088 8099".

set "PORTS=%AURION_PORTS%"
if "%PORTS%"=="" set "PORTS=8098 8088 8099"

echo [AURION] CLEAN: killing python/py and freeing ports: %PORTS%

REM Kill Python processes (best effort).
taskkill /F /IM python.exe /T >nul 2>nul
taskkill /F /IM pythonw.exe /T >nul 2>nul
taskkill /F /IM py.exe /T >nul 2>nul

REM Free listed ports (best effort).
for %%P in (%PORTS%) do (
  for /f "tokens=5" %%I in ('netstat -ano ^| findstr /R /C:":%%P " ^| findstr LISTENING') do (
    taskkill /F /PID %%I >nul 2>nul
  )
)

exit /b 0
