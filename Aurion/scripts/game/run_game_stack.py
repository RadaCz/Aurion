"""Cross-platform game stack runner.

Windows users can still use RUN_GAME_STACK.cmd. This script is the Python equivalent
(useful on any OS and as a single source of truth).

Starts:
  - ticker service
  - (optional) telegram bot if TELEGRAM_BOT_TOKEN is set
  - mini app static+api server

All processes are started as subprocesses and can be stopped with Ctrl+C.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("workdir", help="Game workdir (e.g. ./examples/game_workdir)")
    ap.add_argument("--every", type=int, default=10, help="Ticker interval seconds")
    ap.add_argument("--port", type=int, default=8088, help="Mini app port")
    args = ap.parse_args()

    repo = _repo_root()
    workdir = str(Path(args.workdir))

    env = os.environ.copy()
    env.setdefault("AURION_TICKER_STRICT", "1")

    procs: list[subprocess.Popen] = []
    try:
        # Ticker
        procs.append(
            subprocess.Popen(
                [sys.executable, "-m", "clients.ticker.ticker_service", "--workdir", workdir, "--every", str(args.every)],
                cwd=str(repo),
                env=env,
            )
        )

        # Telegram bot (optional)
        if (env.get("TELEGRAM_BOT_TOKEN") or "").strip():
            procs.append(
                subprocess.Popen(
                    [sys.executable, "-m", "clients.telegram_bot.bot", "--workdir", workdir],
                    cwd=str(repo),
                    env=env,
                )
            )
        else:
            print("[INFO] TELEGRAM_BOT_TOKEN not set -> telegram bot not started")

        # Mini app
        procs.append(
            subprocess.Popen(
                [sys.executable, "-m", "clients.telegram_mini_app.serve", "--port", str(args.port)],
                cwd=str(repo),
                env=env,
            )
        )

        print(f"[OK] Game stack running. MiniApp: http://127.0.0.1:{args.port}/")
        print("Press Ctrl+C to stop.")

        # Wait forever
        while True:
            for p in procs:
                rc = p.poll()
                if rc is not None:
                    raise SystemExit(f"A child process exited early with code {rc}")
            import time

            time.sleep(0.25)

    except KeyboardInterrupt:
        print("\n[INFO] Stopping...")
        return 0
    finally:
        for p in procs:
            try:
                p.terminate()
            except (OSError, subprocess.SubprocessError) as e:
                # Explicit failure: process termination failed
                print(f"[WARN] Failed to terminate process {p.pid}: {e}", file=sys.stderr)
        for p in procs:
            try:
                p.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired) as e:
                # Explicit failure: process wait failed or timeout
                try:
                    p.kill()
                except (OSError, subprocess.SubprocessError) as kill_err:
                    # Explicit failure: process kill failed
                    print(f"[WARN] Failed to kill process {p.pid}: {kill_err}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
