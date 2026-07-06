@echo off
setlocal
REM Smoke: bootstrap studio user, login, list templates.
REM Usage: scripts\CURL_STUDIO_BOOTSTRAP.cmd [base_url] [user] [pass]
REM Default base_url: http://127.0.0.1:8080
REM Default user/pass: demo/demo

set BASE=%~1
if "%BASE%"=="" set BASE=http://127.0.0.1:8080
set USER=%~2
if "%USER%"=="" set USER=demo
set PASS=%~3
if "%PASS%"=="" set PASS=demo

echo [CURL] Register (idempotent) %USER%
curl -s -X POST "%BASE%/auth/register" -H "Content-Type: application/json" --data "{\"user_id\":\"%USER%\",\"password\":\"%PASS%\"}" 
echo.

echo [CURL] Login -> token
for /f "delims=" %%A in ('curl -s -X POST "%BASE%/auth/login" -H "Content-Type: application/json" --data "{\"user_id\":\"%USER%\",\"password\":\"%PASS%\"}"') do set RESP=%%A
echo %RESP%

echo [CURL] Templates (requires token)
REM NOTE: replace TOKEN_HERE manually if you want a one-liner; this is a smoke helper.
echo Copy token from the login response and run:
echo curl -s "%BASE%/api/templates" -H "Authorization: Bearer ^<token^>"
