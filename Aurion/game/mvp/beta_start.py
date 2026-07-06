"""Beta helpers used by the web UI session bootstrap.

The core/game engines stay deterministic and tick-based; this module is only
responsible for preparing a workdir for local web play.
"""

from __future__ import annotations

from pathlib import Path
import hashlib
import json


def read_workdir_beta_config(*, workdir: Path) -> dict:
    """Read optional beta config from workdir.

    If the file is missing or invalid, return an empty dict.
    """

    p = workdir / "beta_config.json"
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}


REQUIRED_BETA_WORKDIR_FILES = (
    "world.json",
    "players.json",
    "villages.json",
    "commands.jsonl",
    "events.jsonl",
)


def _stable_seed_int(seed: object) -> int:
    """Return a deterministic positive int seed from an arbitrary config value."""
    if isinstance(seed, int):
        return int(seed)
    raw = str(seed or "beta")
    return int(hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8], 16)


def ensure_workdir_beta_initialized(*, workdir: Path, cfg: dict) -> None:
    """Ensure the workdir exists and contains the minimal canonical structure.

    This is game-local on purpose: truth/game code must not depend on ops tools.
    Existing truth files are never overwritten.
    """

    from game.mvp.tick_runner import init_workdir

    wd = workdir.resolve()
    wd.mkdir(parents=True, exist_ok=True)
    if (wd / "world.json").exists():
        return
    seed = _stable_seed_int(cfg.get("seed") or "beta")
    try:
        season_length = int(cfg.get("season_length_ticks") or cfg.get("season_length") or 30)
    except (TypeError, ValueError):
        season_length = 30
    init_workdir(str(wd), seed=seed, season_length_ticks=season_length)
