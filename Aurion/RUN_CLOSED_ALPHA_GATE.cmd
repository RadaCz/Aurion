@echo off
call "%~dp0cmd_legacy\RUN_CLOSED_ALPHA_GATE.cmd" %*
exit /b %ERRORLEVEL%
