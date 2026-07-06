@echo off
call "%~dp0cmd_legacy\RUN_GAME_LOOP_GATE.cmd" %*
exit /b %ERRORLEVEL%
