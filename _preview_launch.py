"""Tiny launcher so Claude Preview can boot the AURION single-origin stack.

Preview runs this from the v36 root; we chdir into Aurion/ (the real project root)
and run the serve_and_smoke module with the local single-origin args.
"""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
AURION = os.path.join(HERE, "Aurion")
os.chdir(AURION)
sys.path.insert(0, AURION)
os.environ.setdefault("AURION_OPS_API_KEY", "local_play_ops_key")

sys.argv = [
    "serve_and_smoke_v1",
    "--serve-port", "8099",
    "--base", "http://127.0.0.1:8099",
    "--ticker",
    "--ticker-interval", "1.5",
    "--hold",
]
runpy.run_module("tools.serve_and_smoke_v1", run_name="__main__")
