@echo off
setlocal enabledelayedexpansion

REM Deterministic pytest sharding runner.
REM Usage examples:
REM   RUN_PYTEST_SHARDS.cmd
REM   RUN_PYTEST_SHARDS.cmd 16
REM   RUN_PYTEST_SHARDS.cmd 16 1 10

set CHUNK=%1
if "%CHUNK%"=="" set CHUNK=16

set FROM=%2
if "%FROM%"=="" set FROM=1

set TO=%3
if "%TO%"=="" set TO=0

python tools\verify\pytest_shards.py --chunk %CHUNK% --from-shard %FROM% --to-shard %TO%
set EC=%ERRORLEVEL%

if not "%EC%"=="0" (
  echo.
  echo FAIL: pytest shards returned exit=%EC%
  exit /b %EC%
)

echo.
echo OK: all shards passed.
exit /b 0
