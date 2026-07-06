@echo off
setlocal EnableExtensions
call VERIFY_BLACKOUT.cmd %*
exit /b %ERRORLEVEL%
