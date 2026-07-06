@echo off
python -m pytest -q -m "not longrun"
