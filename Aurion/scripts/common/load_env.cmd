@echo off
setlocal EnableExtensions DisableDelayedExpansion

set "ENV_FILE=%~dp0..\..\.env"
if not exist "%ENV_FILE%" (
  endlocal & exit /b 0
)

for /f "usebackq delims=" %%L in ("%ENV_FILE%") do (
  set "LINE=%%L"
  call :_handle
)

endlocal & exit /b 0

:_handle
setlocal EnableExtensions DisableDelayedExpansion
set "line=%LINE%"
if "%line%"=="" ( endlocal & exit /b 0 )
if "%line:~0,1%"=="#" ( endlocal & exit /b 0 )
if "%line:~0,1%"==";" ( endlocal & exit /b 0 )

set "k="
set "v="
for /f "tokens=1* delims==" %%A in ("%line%") do (
  set "k=%%A"
  set "v=%%B"
)

if "%k%"=="" ( endlocal & exit /b 0 )

call set "already=%%%k%%%"
if defined already ( endlocal & exit /b 0 )

endlocal & set "%k%=%v%" & exit /b 0
