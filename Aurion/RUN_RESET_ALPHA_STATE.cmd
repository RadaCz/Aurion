@echo off
call "%~dp0cmd_legacy\RUN_RESET_ALPHA_STATE.cmd" %*
exit /b %ERRORLEVEL%
