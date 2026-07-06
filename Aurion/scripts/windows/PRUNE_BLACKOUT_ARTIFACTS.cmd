@echo off
setlocal

REM Deletes local bot-run artefacts to shrink ZIP size.
REM Safe: this does not modify code, only deletes generated workdirs.

if exist game_work_blackout (
  rmdir /s /q game_work_blackout
)
if exist game_work_blackout_warmup (
  rmdir /s /q game_work_blackout_warmup
)

echo [AURION] PRUNE_BLACKOUT_ARTIFACTS done.
exit /b 0
