@echo off
setlocal enableextensions

REM Aurion Public Beta launcher (Windows) — CANONICAL player client.
REM Serves aurion_web/play.html AND /api on ONE origin (single-origin reverse proxy) with a LIVE
REM world ticker, bound to 0.0.0.0 so other devices on your LAN can connect. Studio is at /studio.
REM This is the SAME client AURION_PLAY.cmd opens and the golden-loop verifies — no more /game split-brain.
REM See PLAYER_CANONICAL_ENTRYPOINT.md. For real public HTTPS use the Caddy deploy (deploy/linux/).

set "ROOT=%~dp0"
cd /d "%ROOT%"

if "%AURION_PORT%"=="" set "AURION_PORT=8098"
if "%AURION_BIND%"=="" set "AURION_BIND=0.0.0.0"
REM Public host shown to users (set this to your LAN IP or public domain).
if "%AURION_PUBLIC_HOST%"=="" set "AURION_PUBLIC_HOST=127.0.0.1"
if not defined AURION_OPS_API_KEY set "AURION_OPS_API_KEY=public_beta_ops_key"

if defined AURION_PYTHON (
  set "PY=%AURION_PYTHON%"
) else (
  set "PY=python"
  python -c "import sys" >nul 2>nul
  if errorlevel 1 (
    py -3 -c "import sys" >nul 2>nul
    if errorlevel 1 (
      echo.
      echo [PUBLIC_BETA] ERROR: Python not found. Set AURION_PYTHON to python.exe or install Python 3.
      pause
      exit /b 2
    )
    set "PY=py -3"
  )
)

for /f "tokens=*" %%A in ('netstat -ano ^| findstr /R /C:":%AURION_PORT% .*LISTENING"') do (
  echo.
  echo [PUBLIC_BETA] ERROR: Port %AURION_PORT% is already in use.
  pause
  exit /b 3
)

REM Canonical single-origin stack: play.html + /api + Studio + in-process world ticker.
start "AURION_PUBLIC_SERVER" cmd /c "%PY% -m tools.serve_and_smoke_v1 --serve-port %AURION_PORT% --base http://127.0.0.1:%AURION_PORT% --bind %AURION_BIND% --ticker --ticker-interval 3 --hold"

REM Wait for the canonical player URL to come up.
%PY% -c "exec(\"import sys,urllib.request,time\\nport=int(r'%AURION_PORT%')\\nok=False\\nfor _ in range(250):\\n    try:\\n        r=urllib.request.urlopen('http://127.0.0.1:%AURION_PORT%/play.html', timeout=0.3)\\n        ok=(r.status==200)\\n        r.close()\\n        if ok: break\\n    except Exception:\\n        time.sleep(0.1)\\nprint('[PUBLIC_BETA] play_html_ok='+str(ok))\\nsys.exit(0 if ok else 1)\")"
if errorlevel 1 (
  echo.
  echo [PUBLIC_BETA] ERROR: play.html health gate failed.
  pause
  exit /b 4
)

echo.
echo [PUBLIC_BETA] Aurion public beta started (canonical play.html).
echo [PUBLIC_BETA] Bind: %AURION_BIND%:%AURION_PORT%  (open your firewall for this port)
echo [PUBLIC_BETA] Player URL:  http://%AURION_PUBLIC_HOST%:%AURION_PORT%/play.html
echo [PUBLIC_BETA] Studio URL:  http://%AURION_PUBLIC_HOST%:%AURION_PORT%/studio
echo [PUBLIC_BETA] Stop: close the server window.
echo.

endlocal
