@echo off
setlocal
REM Phase 2.2 replay proof (writes reports into the workdir).
REM Usage: PHASE2_2_REPLAY_PROOF.cmd <workdir>

if "%~1"=="" (
  echo Usage: %~nx0 ^<workdir^>
  exit /b 2
)

python -m tools.phase2_2_replay_proof --workdir "%~1" --ticks 3 --seed 1
