@echo off

REM Unified one-command smoke for Aurion.
REM Runs:
REM  - Vertical Slice VS1 smoke (game core loop)
REM  - VERIFY_GAME (game invariants + proof)
REM  - VERIFY_STUDIO (studio pipeline)

setlocal EnableExtensions
pushd "%~dp0\..\.."

echo [AURION] SMOKE_ALL: VS1
call scripts\vs\smoke_vs1.cmd
if not "%errorlevel%"=="0" (
  echo [AURION] SMOKE_ALL: FAILED at SMOKE_VS1
  popd
  exit /b 1
)

echo [AURION] SMOKE_ALL: VERIFY_GAME
call scripts\game\verify_game.cmd
if not "%errorlevel%"=="0" (
  echo [AURION] SMOKE_ALL: FAILED at VERIFY_GAME
  popd
  exit /b 1
)

echo [AURION] SMOKE_ALL: VERIFY_STUDIO
call scripts\studio\verify_studio_gate.cmd
if not "%errorlevel%"=="0" (
  echo [AURION] SMOKE_ALL: FAILED at VERIFY_STUDIO
  popd
  exit /b 1
)

echo [AURION] SMOKE_ALL: PASS
popd
exit /b 0
