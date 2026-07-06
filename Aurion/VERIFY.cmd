@echo off
call "%~dp0cmd_legacy\VERIFY.cmd" %*
exit /b %ERRORLEVEL%

