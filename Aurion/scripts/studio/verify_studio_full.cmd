@echo off
pushd "%~dp0\..\.."
setlocal

rem One Windows verification path (minimal):
rem 1) python -m venv .venv
rem 2) .\.venv\Scripts\activate
rem 3) pip install -e .
rem 4) pytest
rem 5) RUN_STUDIO.cmd studio_work 8099 off

echo [1/5] Create venv
python -m venv .venv || exit /b 1

echo [2/5] Activate venv
call .\.venv\Scripts\activate || exit /b 1

echo [3/5] Install editable
python -m pip install -e . || exit /b 1

echo [4/5] Run tests
pytest || exit /b 1

echo [5/5] Start Studio (Ctrl+C to stop)
echo   Then open: http://127.0.0.1:8099/ui/index.html
call scripts\studio\run_studio.cmd studio_work 8099 off
set "EC=%errorlevel%"

echo.
echo Studio stopped.
pause

endlocal & set "EC=%EC%"
popd
exit /b %EC%
