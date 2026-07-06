@echo off
call "%~dp0cmd_legacy\RUN_RESET_DEMO_STATE.cmd" %*
exit /b %ERRORLEVEL%
