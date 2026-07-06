@echo off
setlocal enabledelayedexpansion

REM UI/browser smoke tests (Playwright). Skipped unless --run-ui is provided.
REM This script installs dependencies in the current Python environment.

python -m pip install -q playwright
python -m playwright install chromium

pytest -m ui --run-ui

endlocal
