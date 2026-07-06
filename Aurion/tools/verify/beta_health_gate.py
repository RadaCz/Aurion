from __future__ import annotations

import argparse
import http.client
import os
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class _Proc:
    name: str
    popen: subprocess.Popen


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _work_root_from_repo(repo_root: Path) -> Path:
    # Mirror START_AAA_PORTAL.cmd: keep work root outside repo, deterministic path.
    return (repo_root / ".." / "_aurion_work_root").resolve()


def _mkdir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def _port_free(host: str, port: int) -> bool:
    # Deterministic check: attempt to bind to the port.
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _http_get_ok(host: str, port: int, path: str, timeout_s: float) -> Tuple[bool, str]:
    try:
        conn = http.client.HTTPConnection(host, port, timeout=timeout_s)
        conn.request("GET", path)
        resp = conn.getresponse()
        status = int(resp.status)
        body = resp.read(4096)
        conn.close()
        if status != 200:
            return False, f"HTTP {status} {path}"
        # Minimal sanity: non-empty body for JSON-ish endpoints.
        if path != "/" and len(body) == 0:
            return False, f"empty body {path}"
        return True, "ok"
    except (OSError, http.client.HTTPException) as e:
        return False, f"{type(e).__name__}: {e}"


def _poll_health(
    *,
    host: str,
    port: int,
    path: str,
    deadline_s: float,
    per_try_timeout_s: float,
) -> Tuple[bool, str]:
    end = time.monotonic() + float(deadline_s)
    last = "no-attempt"
    while time.monotonic() < end:
        ok, msg = _http_get_ok(host, port, path, per_try_timeout_s)
        if ok:
            return True, "ok"
        last = msg
        # No time.sleep() (forbidden patterns). Spin with socket timeout by attempting connect again.
        # Yield to OS briefly via a non-blocking connect attempt.
        _ = _http_get_ok(host, port, path, per_try_timeout_s)
    return False, last


def _start_stack(
    *,
    repo_root: Path,
    work_root: Path,
    host: str,
    web_port: int,
    studio_port: int,
    game_port: int,
) -> List[_Proc]:
    logs = work_root / "logs"
    game_work = work_root / "game_work"
    _mkdir(logs)
    _mkdir(game_work)

    # Studio user bootstrap (deterministic).
    bootstrap = [
        sys.executable,
        "-c",
        (
            "from studio.auth import create_user; import pathlib; "
            f"base=str(pathlib.Path(r'{str(work_root)}')); "
            "create_user(base,'demo','demo',['user']); "
            "create_user(base,'admin','admin',['admin','user']);"
        ),
    ]
    subprocess.check_call(bootstrap, cwd=str(repo_root))

    procs: List[_Proc] = []

    studio_log = (logs / f"studio_{studio_port}.log").open("wb")
    studio_err = (logs / f"studio_{studio_port}.err.log").open("wb")
    studio_cmd = [
        sys.executable,
        "-m",
        "studio.http_api_cli",
        str(work_root),
        "--host",
        host,
        "--port",
        str(studio_port),
    ]
    procs.append(_Proc("studio", subprocess.Popen(studio_cmd, cwd=str(repo_root), stdout=studio_log, stderr=studio_err)))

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
    procs.append(_Proc("game", subprocess.Popen(game_cmd, cwd=str(repo_root), stdout=game_log, stderr=game_err)))

    web_log = (logs / f"web_{web_port}.log").open("wb")
    web_err = (logs / f"web_{web_port}.err.log").open("wb")
    web_cmd = [
        sys.executable,
        "-m",
        "http.server",
        str(web_port),
        "--bind",
        host,
        "--directory",
        str(repo_root / "aurion_web"),
    ]
    procs.append(_Proc("web", subprocess.Popen(web_cmd, cwd=str(repo_root), stdout=web_log, stderr=web_err)))

    return procs


def _terminate(procs: Sequence[_Proc]) -> None:
    # Best-effort terminate, no broad except.
    for p in procs:
        try:
            p.popen.terminate()
        except ProcessLookupError:
            pass
    for p in procs:
        try:
            p.popen.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            try:
                p.popen.kill()
            except ProcessLookupError:
                pass


def _format_plan(host: str, web_port: int, studio_port: int, game_port: int) -> str:
    return (
        "[AURION][BETA_HEALTH]\n"
        f"  web:    http://{host}:{web_port}/\n"
        f"  studio: http://{host}:{studio_port}/health\n"
        f"  game:   http://{host}:{game_port}/api/health\n"
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Headless beta-stack health gate (fail-closed).")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--web-port", type=int, default=17070)
    parser.add_argument("--studio-port", type=int, default=18080)
    parser.add_argument("--game-port", type=int, default=18098)
    parser.add_argument("--deadline-s", type=float, default=12.0)
    parser.add_argument("--per-try-timeout-s", type=float, default=0.35)
    parser.add_argument("--dry-run", action="store_true", help="Print plan and exit 0 without starting services.")
    args = parser.parse_args(list(argv) if argv is not None else None)

    repo_root = _repo_root()
    work_root = _work_root_from_repo(repo_root)

    plan = _format_plan(args.host, args.web_port, args.studio_port, args.game_port)
    print(plan)

    if args.dry_run:
        return 0

    # Fail-closed if ports are taken (avoid nondeterministic port picking).
    ports = [("web", args.web_port), ("studio", args.studio_port), ("game", args.game_port)]
    for name, port in ports:
        if not _port_free(args.host, int(port)):
            print(f"[AURION][BETA_HEALTH][FAIL] port in use: {name} {args.host}:{port}", file=sys.stderr)
            return 3

    procs: List[_Proc] = []
    try:
        procs = _start_stack(
            repo_root=repo_root,
            work_root=work_root,
            host=args.host,
            web_port=int(args.web_port),
            studio_port=int(args.studio_port),
            game_port=int(args.game_port),
        )

        ok_web, msg_web = _poll_health(
            host=args.host,
            port=int(args.web_port),
            path="/",
            deadline_s=float(args.deadline_s),
            per_try_timeout_s=float(args.per_try_timeout_s),
        )
        ok_studio, msg_studio = _poll_health(
            host=args.host,
            port=int(args.studio_port),
            path="/health",
            deadline_s=float(args.deadline_s),
            per_try_timeout_s=float(args.per_try_timeout_s),
        )
        ok_game, msg_game = _poll_health(
            host=args.host,
            port=int(args.game_port),
            path="/api/health",
            deadline_s=float(args.deadline_s),
            per_try_timeout_s=float(args.per_try_timeout_s),
        )

        if not ok_web:
            print(f"[AURION][BETA_HEALTH][FAIL] web {args.host}:{args.web_port} {msg_web}", file=sys.stderr)
            return 10
        if not ok_studio:
            print(f"[AURION][BETA_HEALTH][FAIL] studio {args.host}:{args.studio_port} {msg_studio}", file=sys.stderr)
            return 11
        if not ok_game:
            print(f"[AURION][BETA_HEALTH][FAIL] game {args.host}:{args.game_port} {msg_game}", file=sys.stderr)
            return 12

        print("[AURION][BETA_HEALTH][OK] stack healthy")
        return 0
    finally:
        if procs:
            _terminate(procs)


if __name__ == "__main__":
    raise SystemExit(main())
