@echo off
setlocal
REM First aid: reconcile + unlock stale locks + rebuild leaderboard + validate invariants.
REM Example:
REM   REPAIR_WORKDIR.cmd --workdir C:\aurion_workdirs\beta_v181
python tools\repair_reconcile_all.py %*
exit /b %ERRORLEVEL%
