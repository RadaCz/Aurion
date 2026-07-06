"""Wrapper for play.py to satisfy RUN.cmd expectations.

This file exists to satisfy any references to scripts/windows/play.py.
It simply delegates to the root play.py.
"""
import runpy
import sys
from pathlib import Path

# Get repo root (two levels up from scripts/windows/)
repo_root = Path(__file__).resolve().parents[2]
play_py = repo_root / "play.py"

if not play_py.exists():
    print(f"ERROR: play.py not found at {play_py}", file=sys.stderr)
    sys.exit(1)

# Change to repo root and run play.py
sys.path.insert(0, str(repo_root))
runpy.run_path(str(play_py), run_name="__main__")
