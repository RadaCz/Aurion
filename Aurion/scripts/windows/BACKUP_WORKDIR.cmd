@echo off
setlocal
REM Backup snapshots of a workdir.
REM Example:
REM   BACKUP_WORKDIR.cmd --workdir C:\aurion_workdirs\beta_v181 --keep 20
python tools\backup_workdir.py %*
exit /b %ERRORLEVEL%
