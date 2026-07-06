@echo off
setlocal
if "%~1"=="" (
  python -m tools.human_playtest_backlog_v1
) else (
  python -m tools.human_playtest_backlog_v1 --triage "%~1"
)
endlocal
