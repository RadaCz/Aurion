"""One-button PLAY launcher — ensures a healthy single-origin stack on :8080.

Fixes the common local failure mode: a stale reverse proxy keeps listening while
the game backend is dead, so /api/* returns 502 and the village never spawns.
"""

from __future__ import annotations

import argparse
import http.client
import json
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _pids_listening_on(port: int) -> List[int]:
    pids: List[int] = []
    try:
        out = subprocess.check_output(["netstat", "-ano"], text=True, errors="replace")
    except (OSError, subprocess.CalledProcessError):
        return pids
    needle = f":{port}"
    for line in out.splitlines():
        if "LISTENING" not in line.upper():
            continue
        if needle not in line:
            continue
        parts = line.split()
        if not parts:
            continue
        pid_s = parts[-1]
        if pid_s.isdigit():
            pids.append(int(pid_s))
    return sorted(set(pids))


def stack_healthy(port: int, *, timeout: float = 3.0) -> bool:
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        try:
            conn.request("GET", "/api/health")
            resp = conn.getresponse()
            body = resp.read(4096)
            if resp.status != 200:
                return False
            doc = json.loads(body.decode("utf-8"))
            return isinstance(doc, dict)
        finally:
            conn.close()
    except (OSError, ValueError, TypeError, json.JSONDecodeError, http.client.HTTPException):
        return False


def beta_start_ok(port: int, *, timeout: float = 8.0) -> bool:
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        try:
            conn.request("POST", "/api/game/beta/start", body=b"{}", headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            body = resp.read(8192)
            if resp.status != 200:
                return False
            doc = json.loads(body.decode("utf-8"))
            return bool(doc.get("ok")) and bool(doc.get("player_id"))
        finally:
            conn.close()
    except (OSError, ValueError, TypeError, json.JSONDecodeError, http.client.HTTPException):
        return False


def kill_listeners_on(port: int) -> List[int]:
    killed: List[int] = []
    for pid in _pids_listening_on(port):
        try:
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], check=False, capture_output=True, text=True)
            killed.append(pid)
        except OSError:
            pass
    return killed


def wait_for_stack(port: int, *, seconds: float = 45.0) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if stack_healthy(port) and beta_start_ok(port):
            return True
        time.sleep(0.5)
    return stack_healthy(port)


def start_stack(*, port: int, ticker_interval: float) -> None:
    cmd = [
        sys.executable,
        "-m",
        "tools.serve_and_smoke_v1",
        "--serve-port",
        str(port),
        "--base",
        f"http://127.0.0.1:{port}",
        "--ticker",
        "--ticker-interval",
        str(ticker_interval),
        "--hold",
    ]
    creationflags = 0
    if sys.platform == "win32":
        creationflags = subprocess.CREATE_NEW_CONSOLE  # type: ignore[attr-defined]
    subprocess.Popen(cmd, cwd=str(ROOT), creationflags=creationflags)


def run_play(*, port: int = 8080, open_browser: bool = True, ticker_interval: float = 3.0) -> int:
    base = f"http://127.0.0.1:{port}"
    play_url = f"{base}/play.html?onboard=1"

    if stack_healthy(port) and beta_start_ok(port):
        print(f"[PLAY] Stack already healthy on {base}")
    else:
        pids = _pids_listening_on(port)
        if pids:
            print(f"[PLAY] Unhealthy listener on :{port} (pids={pids}) — stopping stale stack…")
            killed = kill_listeners_on(port)
            if killed:
                print(f"[PLAY] Stopped pids: {killed}")
            time.sleep(1.0)
        print(f"[PLAY] Starting single-origin stack on {base} …")
        start_stack(port=port, ticker_interval=ticker_interval)
        if not wait_for_stack(port, seconds=45.0):
            print(f"[PLAY] ERROR: stack did not become healthy on {base}", file=sys.stderr)
            print("[PLAY] Check the AURION_PLAY console window for Python errors.", file=sys.stderr)
            return 2
        print("[PLAY] Stack ready (health + beta/start OK)")

    if open_browser:
        webbrowser.open(play_url)
    print(f"[PLAY] Open: {play_url}")
    print(f"[PLAY] Studio: {base}/studio/")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Aurion PLAY launcher (healthy stack on :8080)")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--ticker-interval", type=float, default=3.0)
    args = ap.parse_args(argv)
    return run_play(port=int(args.port), open_browser=not args.no_browser, ticker_interval=float(args.ticker_interval))


if __name__ == "__main__":
    raise SystemExit(main())
