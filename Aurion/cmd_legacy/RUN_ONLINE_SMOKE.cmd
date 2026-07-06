@echo off
setlocal
REM Single-domain online smoke (Online Baseline, BLOK E).
REM Walks one public base URL: / /game /api /studio /status /proofs + ops auth.
REM Defaults to the local dry-run proxy. Examples:
REM   RUN_ONLINE_SMOKE.cmd
REM   RUN_ONLINE_SMOKE.cmd https://your-domain
set BASE=%1
if "%BASE%"=="" set BASE=http://127.0.0.1:8088
python -m tools.aurion_online_smoke_v2 --base %BASE%
endlocal
