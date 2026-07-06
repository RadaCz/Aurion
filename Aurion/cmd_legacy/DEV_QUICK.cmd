@echo off
setlocal enableextensions enabledelayedexpansion
title AURION — Dev Quick Start

REM =============================================================
REM DEV_QUICK.cmd
REM One-click developer launcher.
REM
REM Starts in order:
REM   1) Game API     → http://127.0.0.1:8098/
REM   2) Aurion Web   → http://127.0.0.1:7070/
REM   3) Waits for Game API to respond (up to 15s)
REM   4) Opens Phaser game in default browser
REM
REM Logs go to: ..\_ aurion_work_root\logs\
REM To stop:    Close the console windows  OR  run  STOP_AAA_PORTAL.cmd
REM
REM Tip: Set AURION_NO_BROWSER=1 to suppress auto-open browser.
REM =============================================================

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
cd /d "%ROOT%"

REM ---- Resolve work root ----
for /f "delims=" %%A in ('python -c "import pathlib; print((pathlib.Path(r'%ROOT:\=/%') / '..' / '_aurion_work_root').resolve())"') do set "WORK_ROOT=%%A"
set "GAME_WORK=%WORK_ROOT%\game_work"
set "LOGS=%WORK_ROOT%\logs"

if not exist "%WORK_ROOT%" mkdir "%WORK_ROOT%" >nul 2>nul
if not exist "%GAME_WORK%" mkdir "%GAME_WORK%" >nul 2>nul
if not exist "%LOGS%"      mkdir "%LOGS%"      >nul 2>nul

echo.
echo ============================================================
echo           A U R I O N   D E V   Q U I C K   S T A R T
echo ============================================================
echo.
echo  Work root : %WORK_ROOT%
echo  Game log  : %LOGS%\game_8098.log
echo  Web log   : %LOGS%\web_7070.log
echo.

REM ---- Bootstrap studio users (silent, best-effort) ----
python -c "from studio.auth import create_user; import pathlib; base=str(pathlib.Path(r'%WORK_ROOT%')); create_user(base,'demo','demo',['user']); create_user(base,'admin','admin',['admin','user']);" >nul 2>nul

REM ---- Start Game API (port 8098) ----
echo [1/3] Starting Game API on port 8098...
start "Aurion Game API :8098" /B cmd /c ^"python -m clients.game_api.service --workdir ^"%GAME_WORK%^" --host 127.0.0.1 --port 8098 1^>^"%LOGS%\game_8098.log^" 2^>^&1^"

REM ---- Start Web server (port 7070) ----
echo [2/3] Starting Aurion Web on port 7070...
start "Aurion Web :7070" /B cmd /c ^"python -m http.server 7070 --bind 127.0.0.1 --directory aurion_web 1^>^"%LOGS%\web_7070.log^" 2^>^&1^"

REM ---- Wait for Game API ----
echo [3/3] Waiting for Game API to be ready...
set "READY=0"
set "TRIES=0"
:WAIT_LOOP
  set /a TRIES+=1
  python -c "import urllib.request,sys; r=urllib.request.urlopen('http://127.0.0.1:8098/',timeout=2); sys.exit(0 if r.status<500 else 1)" >nul 2>nul
  if "%ERRORLEVEL%"=="0" (
    set "READY=1"
    goto :WAIT_DONE
  )
  if %TRIES% GEQ 15 goto :WAIT_DONE
  timeout /t 1 /nobreak >nul
  goto :WAIT_LOOP
:WAIT_DONE

if "%READY%"=="1" (
  echo  Game API is UP.
) else (
  echo  Game API did not respond in 15s — it may still be starting.
  echo  Check: %LOGS%\game_8098.log
)

REM ---- Open browser ----
if not "%AURION_NO_BROWSER%"=="1" (
  echo.
  echo  Opening game in browser...
  start "" "http://127.0.0.1:7070/game/phaser_game.html"
)

echo.
echo ============================================================
echo  RUNNING  ^|  Studio: not started ^(use START_AAA_PORTAL.cmd^)
echo           ^|  Game API  : http://127.0.0.1:8098/
echo           ^|  Web       : http://127.0.0.1:7070/
echo           ^|  Phaser    : http://127.0.0.1:7070/game/phaser_game.html
echo ============================================================
echo.
echo  Press any key to stop all servers and exit...
pause >nul

REM ---- Stop servers ----
echo.
echo  Stopping servers...
for /f "tokens=5" %%P in ('netstat -ano 2^>nul ^| findstr ":8098 "') do (
  taskkill /PID %%P /F >nul 2>nul
)
for /f "tokens=5" %%P in ('netstat -ano 2^>nul ^| findstr ":7070 "') do (
  taskkill /PID %%P /F >nul 2>nul
)
echo  Done.
exit /b 0
