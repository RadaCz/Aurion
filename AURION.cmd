@echo off
setlocal enableextensions

REM Root launcher (F0): run AURION from anywhere - double-click this at the
REM repo root or call it from any CWD. Delegates into Aurion\AURION.cmd,
REM which resolves its own paths via %~dp0.

call "%~dp0Aurion\AURION.cmd" %*
exit /b %ERRORLEVEL%
