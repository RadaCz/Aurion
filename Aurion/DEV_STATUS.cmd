@echo off
call "%~dp0cmd_legacy\DEV_STATUS.cmd" %*
exit /b %ERRORLEVEL%
