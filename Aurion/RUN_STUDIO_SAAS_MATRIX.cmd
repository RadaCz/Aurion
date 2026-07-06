@echo off
REM Forwarder — implementation in cmd_legacy/
call "%~dp0cmd_legacy\RUN_STUDIO_SAAS_MATRIX.cmd" %*
exit /b %ERRORLEVEL%
