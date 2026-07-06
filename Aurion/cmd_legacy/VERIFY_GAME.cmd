@echo off
setlocal EnableExtensions
call scripts\game\verify_game.cmd %*
exit /b %ERRORLEVEL%
