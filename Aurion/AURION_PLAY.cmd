@echo off
setlocal enableextensions

REM Aurion: one-button PLAY -> CANONICAL single-origin player client (aurion_web/play.html).
REM Ensures a HEALTHY stack on :8080 (kills stale 502 proxy) before opening the browser.

set "ROOT=%~dp0"
cd /d "%ROOT%"

if not defined AURION_OPS_API_KEY set "AURION_OPS_API_KEY=local_play_ops_key"

REM ---- Locate a usable Python 3 --------------------------------------------
REM goto-based (not nested if/errorlevel blocks) so batch parsing can't drop a
REM detected interpreter. Each probe ACTUALLY runs Python, so the Microsoft
REM Store "python" stub (which errors instead of running) is rejected.
set "PYRUN="

REM 1) Explicit override always wins (quoted so a path with spaces works).
if defined AURION_PYTHON ( set "PYRUN="%AURION_PYTHON%"" & goto :HAVE_PY )

REM 2) 'python' on PATH.
python -c "import sys" >nul 2>nul && ( set "PYRUN=python" & goto :HAVE_PY )

REM 3) Windows 'py -3' launcher.
py -3 -c "import sys" >nul 2>nul && ( set "PYRUN=py -3" & goto :HAVE_PY )

REM 4) Repo-local virtualenv, only if present.
if exist "%ROOT%.venv\Scripts\python.exe" ( "%ROOT%.venv\Scripts\python.exe" -c "import sys" >nul 2>nul && ( set "PYRUN="%ROOT%.venv\Scripts\python.exe"" & goto :HAVE_PY ) )

REM 5) Bundled runtime, only if it exists on disk.
if exist "%ROOT%.codex\python\python.exe" ( "%ROOT%.codex\python\python.exe" -c "import sys" >nul 2>nul && ( set "PYRUN="%ROOT%.codex\python\python.exe"" & goto :HAVE_PY ) )

echo.
echo [PLAY] ERROR: No usable Python 3 was found.
echo.
echo [PLAY] Fix any ONE of these, then run AURION.cmd play again:
echo [PLAY]   1^) Install Python 3 from https://www.python.org/downloads/ ^(tick "Add python to PATH"^).
echo [PLAY]   2^) Point Aurion at your Python:  set AURION_PYTHON=C:\full\path\to\python.exe
echo [PLAY]   3^) If typing "python" opens the Microsoft Store, turn OFF the alias:
echo [PLAY]      Settings ^> Apps ^> Advanced app settings ^> App execution aliases ^> python: Off
echo.
pause
exit /b 2

:HAVE_PY
echo [PLAY] Using Python: %PYRUN%
if "%AURION_NO_BROWSER%"=="1" (
  %PYRUN% -m tools.play_launcher_v1 --no-browser
) else (
  %PYRUN% -m tools.play_launcher_v1
)
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo.
  echo [PLAY] Launcher exited with code %RC%. If port 8080 was stuck, close any old
  echo [PLAY] AURION_PLAY window and retry, or run "AURION.cmd stop" first.
  pause
)
exit /b %RC%
