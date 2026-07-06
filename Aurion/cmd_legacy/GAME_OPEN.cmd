@echo off
REM =============================================================
REM GAME_OPEN.cmd
REM Open the Aurion Phaser game in the default browser.
REM Assumes DEV_QUICK.cmd or START_AAA_PORTAL.cmd is already running.
REM =============================================================
echo Opening Aurion Phaser game...
start "" "http://127.0.0.1:7070/game/phaser_game.html"
REM Fallback: direct game API serve
ping -n 1 -w 800 127.0.0.1 >nul 2>nul
python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:7070/',timeout=1)" >nul 2>nul
if not "%ERRORLEVEL%"=="0" (
  echo  Port 7070 not responding — trying game API at 8098 directly...
  start "" "http://127.0.0.1:8098/"
)
exit /b 0
