@echo off
setlocal EnableExtensions EnableDelayedExpansion

REM Aurion Game API smoke (Windows)
REM
REM Usage:
REM   tools\curl_smoke_game_api.cmd [base_url] [player_id]
REM
REM Example:
REM   tools\curl_smoke_game_api.cmd http://127.0.0.1:8098 alice

set "BASE_URL=%~1"
if "%BASE_URL%"=="" set "BASE_URL=http://127.0.0.1:8098"

set "PLAYER_ID=%~2"
if "%PLAYER_ID%"=="" set "PLAYER_ID=alice"

echo [CURL_SMOKE] base_url=%BASE_URL% player_id=%PLAYER_ID%

set "TMP=%TEMP%\aurion_curl_smoke_%RANDOM%.json"

REM 1) Health
echo [CURL_SMOKE] GET health: %BASE_URL%/api/health
curl -fsS "%BASE_URL%/api/health" > "%TMP%" || goto :fail
findstr /I /R /C:"\"status\"[ ]*:[ ]*\"ok\"" "%TMP%" >nul || goto :fail

REM 2) Game health
echo [CURL_SMOKE] GET game_health: %BASE_URL%/api/game/health
curl -fsS "%BASE_URL%/api/game/health" > "%TMP%" || goto :fail
findstr /I /R /C:"\"status\"[ ]*:[ ]*\"ok\"" "%TMP%" >nul || goto :fail

REM 3) E2E command + tick flow is implemented in PowerShell (JSON + quoting + parsing).
REM Call:
REM   powershell -NoProfile -ExecutionPolicy Bypass -File tools\smoke_game_e2e.ps1 -BaseUrl %BASE_URL% -PlayerId %PLAYER_ID%

del "%TMP%" >nul 2>nul
echo [CURL_SMOKE] OK
exit /b 0

:fail
echo [CURL_SMOKE] FAIL
type "%TMP%" 2>nul
del "%TMP%" >nul 2>nul
exit /b 2
