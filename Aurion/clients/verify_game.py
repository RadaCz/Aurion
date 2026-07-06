from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str], *, cwd: Path | None = None) -> int:
    print(">", " ".join(cmd))
    p = subprocess.run(cmd, cwd=str(cwd) if cwd else None)
    return p.returncode


def ensure_venv(venv_dir: Path) -> Path:
    py = venv_dir / "Scripts" / "python.exe"
    if py.exists():
        return py
    print(f"Creating venv: {venv_dir}")
    rc = run([sys.executable, "-m", "venv", str(venv_dir)])
    if rc != 0:
        raise SystemExit(rc)
    return py


def pip_install(py: Path, reqs: list[str]) -> None:
    run([str(py), "-m", "pip", "install", "-q", "--upgrade", "pip"])
    if reqs:
        run([str(py), "-m", "pip", "install", "-q", *reqs])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True, help="Game workdir, e.g. .\\examples\\game_workdir")
    ap.add_argument("--every", type=int, default=10)
    ap.add_argument("--no-pytest", action="store_true")
    ap.add_argument("--no-bot-deps", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parents[1]
    venv_dir = root / ".venv_game"
    py = ensure_venv(venv_dir)

    # install project editable + bot deps
    # Editable install gives module resolution like normal dev.
    pip_install(py, ["-e", str(root)])
    if not args.no_bot_deps:
        pip_install(py, ["python-telegram-bot==21.6"])

    # Run tests
    if not args.no_pytest:
        rc = run([str(py), "-m", "pytest"], cwd=root)
        if rc != 0:
            return rc

    # Run one tick to verify engine path
    rc = run([str(py), "-m", "clients.ticker.ticker_service", args.workdir, "--once", "--every", str(args.every)], cwd=root)
    if rc != 0:
        return rc

    print("VERIFY_GAME: OK (pytest + one tick).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
