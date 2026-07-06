@echo off
call "%~dp0cmd_legacy\ENV_CHECK.cmd" %*
exit /b %ERRORLEVEL%

