@echo off

setlocal enableextensions



REM Aurion: one-button PLAY -> CANONICAL single-origin player client (aurion_web/play.html).

REM Ensures a HEALTHY stack on :8080 (kills stale 502 proxy) before opening the browser.



set "ROOT=%~dp0"

cd /d "%ROOT%"



if not defined AURION_OPS_API_KEY set "AURION_OPS_API_KEY=local_play_ops_key"

if defined AURION_PYTHON (

  set "PY=%AURION_PYTHON%"

) else (

  set "PY=python"

  python -c "import sys" >nul 2>nul

  if errorlevel 1 (

    py -3 -c "import sys" >nul 2>nul

    if errorlevel 1 (

      echo.

      echo [PLAY] ERROR: Python not found. Set AURION_PYTHON to python.exe or install Python 3.

      echo.

      pause

      exit /b 2

    )

    set "PY=py -3"

  )

)



if "%AURION_NO_BROWSER%"=="1" (

  "%PY%" -m tools.play_launcher_v1 --no-browser

) else (

  "%PY%" -m tools.play_launcher_v1

)

set "RC=%ERRORLEVEL%"

if not "%RC%"=="0" (

  echo.

  echo [PLAY] Launcher failed. If port 8080 was stuck, close any old AURION_PLAY window and retry.

  pause

)

exit /b %RC%

