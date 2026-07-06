@echo off
setlocal EnableExtensions

set "SCRIPT_DIR=%~dp0"
set "REPO=%SCRIPT_DIR%..\.."
for %%I in ("%REPO%") do set "REPO_ABS=%%~fI"
pushd "%REPO_ABS%" >nul

echo [AURION] STUDIO_GATE: pytest (studio tests only)
pytest -q tests\test_studio_*.py
set "EC=%errorlevel%"

popd >nul
exit /b %EC%
