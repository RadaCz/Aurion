@echo off
setlocal
REM Smoke: create guest session via /api/game/beta/start
REM Usage: scripts\CURL_GAME_BETA_START.cmd [base_url] [nick]
REM Default base_url: http://127.0.0.1:8098
REM Default nick: Radek

set BASE=%~1
if "%BASE%"=="" set BASE=http://127.0.0.1:8098
set NICK=%~2
if "%NICK%"=="" set NICK=Radek

echo [CURL] POST %BASE%/api/game/beta/start (nick=%NICK%)
curl -s -X POST "%BASE%/api/game/beta/start" ^
  -H "Content-Type: application/json" ^
  --data "{\"desired_name\":\"%NICK%\",\"do_register\":true,\"do_open_village\":true,\"immediate_apply\":true}" 

echo.
echo TIP: If you get ok:true, open:
 echo   http://127.0.0.1:8098/?player_id=...^&session_token=...

endlocal
