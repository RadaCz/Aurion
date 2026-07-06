@echo off
python -m pytest -q -m "t1 and not slow_io and not longrun"
