from __future__ import annotations

import argparse
import http.client
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence, Tuple


@dataclass(frozen=True)
class _Proc:
    name: str
    popen: subprocess.Popen


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _work_root_from_repo(repo_root: Path) -> Path:
    return (repo_root / ".." / "_aurion_work_root").resolve()


def _mkdir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def _port_free(host: str, port: int) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _http_get(host: str, port: int, path: str, timeout_s: float) -> Tuple[bool, str, bytes]:
    try:
        conn = http.client.HTTPConnection(host, port, timeout=timeout_s)
        conn.request("GET", path)
        resp = conn.getresponse()
        status = int(resp.status)
        body = resp.read(4096)
        conn.close()
        if status != 200:
            return False, f"HTTP {status} {path}", body
        return True, "ok", body
    except (OSError, http.client.HTTPException) as e:
        return False, f"{type(e).__name__}: {e}", b""


def _poll(host: str, port: int, path: str, deadline_s: float, per_try_timeout_s: float) -> Tuple[bool, str]:
    end = time.monotonic() + float(deadline_s)
    last = "no-attempt"
    while time.monotonic() < end:
        ok, msg, _body = _http_get(host, port, path, per_try_timeout_s)
        if ok:
            return True, "ok"
        last = msg
    return False, last


def _start_game(repo_root: Path, work_root: Path, host: str, game_port: int) -> _Proc:
    logs = work_root / "logs"
    game_work = work_root / "game_work"
    _mkdir(logs)
    _mkdir(game_work)

    game_log = (logs / f"game_{game_port}.log").open("wb")
    game_err = (logs / f"game_{game_port}.err.log").open("wb")
    game_cmd = [
        sys.executable,
        "-m",
        "clients.game_api.service",
        "--workdir",
        str(game_work),
        "--host",
        host,
        "--port",
        str(game_port),
        "--web-root",
        str(repo_root / "clients" / "game_api" / "web_ui"),
    ]
    return _Proc("game", subprocess.Popen(game_cmd, cwd=str(repo_root), stdout=game_log, stderr=game_err))


def _terminate(p: _Proc) -> None:
    try:
        p.popen.terminate()
    except ProcessLookupError:
        return
    try:
        p.popen.wait(timeout=5.0)
    except subprocess.TimeoutExpired:
        try:
            p.popen.kill()
        except ProcessLookupError:
            pass


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Play single-origin gate: ensure game UI root + /api/health are reachable.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--game-port", type=int, default=18098)
    parser.add_argument("--deadline-s", type=float, default=10.0)
    parser.add_argument("--per-try-timeout-s", type=float, default=0.35)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(list(argv) if argv is not None else None)

    repo_root = _repo_root()
    work_root = _work_root_from_repo(repo_root)

    print("[AURION][PLAY_SINGLE_ORIGIN]")
    print(f"  game_root:  http://{args.host}:{args.game_port}/")
    print(f"  game_health:http://{args.host}:{args.game_port}/api/health")

    if args.dry_run:
        return 0

    if not _port_free(args.host, int(args.game_port)):
        print(f"[AURION][PLAY_SINGLE_ORIGIN][FAIL] port in use: {args.host}:{args.game_port}", file=sys.stderr)
        return 3

    proc: Optional[_Proc] = None
    try:
        proc = _start_game(repo_root, work_root, args.host, int(args.game_port))

        ok_root, msg_root = _poll(args.host, int(args.game_port), "/", float(args.deadline_s), float(args.per_try_timeout_s))
        if not ok_root:
            print(f"[AURION][PLAY_SINGLE_ORIGIN][FAIL] root: {msg_root}", file=sys.stderr)
            return 10

        ok_health, msg_health = _poll(args.host, int(args.game_port), "/api/health", float(args.deadline_s), float(args.per_try_timeout_s))
        if not ok_health:
            print(f"[AURION][PLAY_SINGLE_ORIGIN][FAIL] health: {msg_health}", file=sys.stderr)
            return 11

        # Minimal sanity: root should look like HTML.
        ok, _msg, body = _http_get(args.host, int(args.game_port), "/", float(args.per_try_timeout_s))
        if ok:
            head = body[:200].lower()
            if b"<html" not in head and b"<!doctype" not in head:
                print("[AURION][PLAY_SINGLE_ORIGIN][FAIL] root did not look like HTML", file=sys.stderr)
                return 12

        print("[AURION][PLAY_SINGLE_ORIGIN][OK]")
        return 0
    finally:
        if proc is not None:
            _terminate(proc)


if __name__ == "__main__":
    raise SystemExit(main())
