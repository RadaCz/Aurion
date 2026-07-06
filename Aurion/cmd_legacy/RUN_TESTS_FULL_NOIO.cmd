@echo off
python -m pytest -q -m "not longrun and not slow_io"
