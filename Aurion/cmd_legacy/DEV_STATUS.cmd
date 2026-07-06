@echo off
setlocal enableextensions
title AURION — Dev Status

REM =============================================================
REM DEV_STATUS.cmd
REM Show what is running, check HTTP health, tail recent logs.
REM =============================================================

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
cd /d "%ROOT%"

for /f "delims=" %%A in ('python -c "import pathlib; print((pathlib.Path(r'%ROOT:\=/%') / '..' / '_aurion_work_root').resolve())"') do set "WORK_ROOT=%%A"
set "LOGS=%WORK_ROOT%\logs"

echo.
echo ============================================================
echo           A U R I O N   D E V   S T A T U S
echo ============================================================
echo.

REM ---- HTTP health checks ----
echo  Service Health:
python -c "
import urllib.request, sys

def chk(label, url):
    try:
        r = urllib.request.urlopen(url, timeout=2)
        print(f'  [OK ] {label:20s}  {url}  ({r.status})')
    except Exception as e:
        code = getattr(getattr(e,'code',None),'__str__',lambda:str(e))()
        print(f'  [---] {label:20s}  {url}  OFFLINE')

chk('Aurion Web      ', 'http://127.0.0.1:7070/')
chk('Game API        ', 'http://127.0.0.1:8098/')
chk('Studio API      ', 'http://127.0.0.1:8080/')
"
echo.

REM ---- Port occupancy ----
echo  Active ports (7070 / 8080 / 8098):
netstat -ano 2>nul | findstr ":7070\|:8080\|:8098" | findstr "LISTENING"
echo.

REM ---- Work root size ----
echo  Work root: %WORK_ROOT%
if exist "%WORK_ROOT%" (
  python -c "
import pathlib, os
p = pathlib.Path(r'%WORK_ROOT%')
total = sum(f.stat().st_size for f in p.rglob('*') if f.is_file())
print(f'  Size: {total/1024/1024:.1f} MB  |  Files: {sum(1 for _ in p.rglob(\"*\") if _.is_file())}')
" 2>nul
) else (
  echo   Not found.
)
echo.

REM ---- Recent log tails ----
if exist "%LOGS%\game_8098.log" (
  echo  Last 5 lines — game_8098.log:
  python -c "
import pathlib
p = pathlib.Path(r'%LOGS%\game_8098.log')
lines = p.read_text(encoding='utf-8', errors='replace').splitlines()[-5:]
for l in lines: print('   ' + l[:110])
" 2>nul
  echo.
)

if exist "%LOGS%\web_7070.log" (
  echo  Last 5 lines — web_7070.log:
  python -c "
import pathlib
p = pathlib.Path(r'%LOGS%\web_7070.log')
lines = p.read_text(encoding='utf-8', errors='replace').splitlines()[-5:]
for l in lines: print('   ' + l[:110])
" 2>nul
  echo.
)

REM ---- Quick test count ----
echo  Test suite count:
python -m pytest --collect-only -q --no-header 2>nul | python -c "import sys; lines=sys.stdin.read().splitlines(); cnt=[l for l in lines if 'selected' in l or 'test' in l.lower()]; print('  ' + (cnt[-1] if cnt else 'unknown'))" 2>nul
echo.

echo ============================================================
echo  Phaser game : http://127.0.0.1:7070/game/phaser_game.html
echo  Logs folder : %LOGS%
echo ============================================================
echo.
pause
exit /b 0
