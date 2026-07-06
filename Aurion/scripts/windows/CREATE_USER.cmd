@echo off
pushd "%~dp0"
setlocal
set WORKDIR=%~1
set USERID=%~2
set PASS=%~3
set ROLE=%~4
if "%WORKDIR%"=="" set WORKDIR=studio_work
if "%USERID%"=="" (
  echo Usage: CREATE_USER.cmd ^<workdir^> ^<user_id^> ^<password^> [role]
  echo Example: CREATE_USER.cmd studio_work admin admin admin
  exit /b 2
)
if "%PASS%"=="" (
  echo Missing password.
  exit /b 2
)
if "%ROLE%"=="" set ROLE=user
if not exist "%WORKDIR%" mkdir "%WORKDIR%"
python -m studio.auth_cli "%WORKDIR%" create-user --user-id "%USERID%" --password "%PASS%" --role "%ROLE%"
set "EC=%errorlevel%"
endlocal & set "EC=%EC%"
popd
exit /b %EC%
