@echo off
setlocal
REM Moderation CLI wrapper.
REM Examples:
REM   MODERATION.cmd --workdir C:\aurion_workdirs\beta_v181 lock_player badguy
REM   MODERATION.cmd --workdir C:\aurion_workdirs\beta_v181 rename_player badguy Banned_01
REM   MODERATION.cmd --workdir C:\aurion_workdirs\beta_v181 hide_offer offer_123
REM   MODERATION.cmd --workdir C:\aurion_workdirs\beta_v181 wipe_player badguy
python tools\moderation.py %*
exit /b %ERRORLEVEL%
