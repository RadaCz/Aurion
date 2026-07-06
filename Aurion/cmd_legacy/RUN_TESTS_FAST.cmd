@echo off
python -m pytest -q -m "smoke and not longrun"
