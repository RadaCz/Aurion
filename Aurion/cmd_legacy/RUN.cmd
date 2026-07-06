@echo off
setlocal EnableExtensions
set "ROOT=%~dp0.."

REM Legacy RUN dispatcher — forwards to scripts\windows launchers.
if /I "%~1"=="play" (
  call "%ROOT%scripts\windows\run_play.cmd" %*
  exit /b %ERRORLEVEL%
)
if /I "%~1"=="open_beta" (
  call "%ROOT%scripts\windows\run_open_beta.cmd" %*
  exit /b %ERRORLEVEL%
)
if /I "%~1"=="game_stack" (
  call "%ROOT%scripts\windows\run_game_stack.cmd" %*
  exit /b %ERRORLEVEL%
)
if /I "%~1"=="web_stack" (
  call "%ROOT%scripts\windows\run_web_stack.cmd" %*
  exit /b %ERRORLEVEL%
)

echo Usage: RUN.cmd play^|open_beta^|game_stack^|web_stack
exit /b 2
