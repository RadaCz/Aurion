"""Aurion Play Stack (single-process dev runner).

One command local play:
  - Game API serves the Telegram Mini App UI (single origin)
  - Auto ticker loop advances the world

This is OPS convenience code. It is not part of deterministic core logic.
"""

from __future__ import annotations

import argparse
import os
import threading
from pathlib import Path
from typing import Optional, Tuple


def _repo_root() -> Path:
    return Path(__file__).resolve().parent


def _default_data_dir() -> Path:
    raw = str(os.environ.get("AURION_DATA_DIR", "")).strip()
    if raw:
        return Path(raw)
    local = str(os.environ.get("LOCALAPPDATA", "")).strip()
    if local:
        return Path(local) / "Aurion" / "play_data"
    tmp = str(os.environ.get("TEMP", "")).strip() or "/tmp"
    return Path(tmp) / "aurion_play_data"


def _workdir(data_dir: Path) -> Path:
    return data_dir / "game_work"


def _ui_root(repo: Path) -> Path:
    return repo / "clients" / "telegram_mini_app" / "static"


def _ensure_outside_repo(repo: Path, data_dir: Path) -> None:
    repo_abs = repo.resolve()
    dd_abs = data_dir.resolve()
    try:
        dd_abs.relative_to(repo_abs)
        raise SystemExit(
            "AURION_DATA_DIR points inside repo. Set it outside repo root (repo_guard)."
        )
    except ValueError:
        return


def _start_ticker(workdir: Path, every_sec: float, stop: threading.Event) -> threading.Thread:
    from game.mvp.tick_runner import init_workdir, run_tick

    init_workdir(str(workdir))

    def _loop() -> None:
        # OPS loop: wall-clock based.
        while not stop.is_set():
            try:
                contract = str(_repo_root() / "game" / "contracts" / "game_contract_v0.json")
                run_tick(str(workdir), contract_path=contract)
            except (OSError, ValueError, RuntimeError, KeyError, TypeError):
                # ticker must not crash the whole stack; Game API exposes health/details.
                pass
            stop.wait(every_sec)

    t = threading.Thread(target=_loop, name="aurion_ticker", daemon=True)
    t.start()
    return t


def _start_game_api(workdir: Path, ui_root: Path, host: str, port: int) -> Tuple[object, int]:
    from clients.game_api.service import _ServerConfig, create_server

    cfg = _ServerConfig(workdir=str(workdir), web_root=ui_root.resolve())
    httpd, actual = create_server(cfg, host=host, port=port)
    th = threading.Thread(target=httpd.serve_forever, name="aurion_game_api", daemon=True)
    th.start()
    return httpd, actual


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Aurion single-process local play")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8098)
    ap.add_argument("--tick-sec", type=float, default=2.0)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    repo = _repo_root()
    data_dir = _default_data_dir()
    _ensure_outside_repo(repo, data_dir)
    wd = _workdir(data_dir)
    ui = _ui_root(repo)

    if args.dry_run:
        print(str(wd))
        print(str(ui))
        return 0

    wd.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()
    _start_ticker(wd, float(args.tick_sec), stop)
    httpd, actual = _start_game_api(wd, ui, str(args.host), int(args.port))
    print(f"UI:      http://{args.host}:{actual}/")
    print(f"Health:  http://{args.host}:{actual}/api/health")
    try:
        while True:
            stop.wait(0.5)
    except KeyboardInterrupt:
        stop.set()
        try:
            httpd.shutdown()
        except (OSError, ValueError, RuntimeError):
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
