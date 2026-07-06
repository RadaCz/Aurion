@echo off
setlocal
REM Installs pytest-xdist into the current python environment and runs xdist full suite.
python -m pip install --upgrade pip
python -m pip install pytest-xdist
pytest -n auto
endlocal
