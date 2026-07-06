@echo off
setlocal
REM One-button PUBLIC HTTPS proof via a tunnel (ngrok / cloudflared) — no VPS.
REM   1) in another terminal:  ngrok http 8088
REM   2) RUN_TUNNEL_TRUTH.cmd https://<sub>.ngrok-free.dev          (smoke + exit)
REM      RUN_TUNNEL_TRUTH.cmd https://<sub>.ngrok-free.dev hold     (smoke + keep serving)
REM Boots Game + Studio + reverse proxy on 127.0.0.1:8088 in PUBLIC MODE and runs
REM smoke_v2 against the public URL. Writes reports/aurion_online_smoke_tunnel.json.
if "%~1"=="" (
  echo Usage: RUN_TUNNEL_TRUTH.cmd ^<public-base-url^> [hold]
  exit /b 2
)
set HOLD=
if /I "%~2"=="hold" set HOLD=--hold
python -m tools.serve_and_smoke_v1 --serve-port 8088 --base %~1 %HOLD%
endlocal
