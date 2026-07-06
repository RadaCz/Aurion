@echo off
setlocal EnableExtensions

REM AURION 601 deterministic Game API smoke/curl contract.
REM Starts an ephemeral local server unless --base-url is passed through to the Python tool.

python tools\game_api_curl_smoke_contract_v1.py --reset-workdir %*
if errorlevel 1 goto :fail

echo [RUN_SMOKE_CONTRACT] PASS
exit /b 0

:fail
echo [RUN_SMOKE_CONTRACT] FAIL
exit /b 2
