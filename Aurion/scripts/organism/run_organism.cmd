@echo off
setlocal enabledelayedexpansion
pushd "%~dp0\..\.."

REM RUN_ORGANISM.cmd [workdir] [every_sec] [seed]

set "WORKDIR=%~1"
set "EVERY=%~2"
set "SEED=%~3"

if "%WORKDIR%"=="" (
  if not "%AURION_DATA_DIR%"=="" (
    set "WORKDIR=%AURION_DATA_DIR%"
  ) else (
    set "WORKDIR=%CD%\_aurion_workdir"
  )
)

if "%EVERY%"=="" set "EVERY=2.0"
if "%SEED%"=="" set "SEED=1"

echo [AURION] ORGANISM workdir=%WORKDIR%
echo [AURION] tick_every_s=%EVERY% seed=%SEED%

python -m aurion.organism --bootstrap --workdir "%WORKDIR%"
if errorlevel 1 (
  echo [AURION] bootstrap failed
  popd
  exit /b 2
)

python -m aurion.organism --run --workdir "%WORKDIR%" --tick-every %EVERY% --seed %SEED% --stack
set "EC=%errorlevel%"
popd
exit /b %EC%
