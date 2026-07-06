@echo off
setlocal
REM Local single-domain dry run (Online Baseline, BLOK F).
REM One public port in front of Game + Studio, applying the canonical Caddy
REM routing (strip /game + /studio, keep /api). Start Game on 8098 and Studio
REM on 8080 first, run this in one terminal, then in another:
REM   RUN_ONLINE_SMOKE.cmd http://127.0.0.1:8088
set PORT=%1
if "%PORT%"=="" set PORT=8088
python -m tools.local_reverse_proxy_v1 --port %PORT% --game 127.0.0.1:8098 --studio 127.0.0.1:8080
endlocal
