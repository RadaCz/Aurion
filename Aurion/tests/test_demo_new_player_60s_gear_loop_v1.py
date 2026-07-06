from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

_GEAR_LOOP_TIMEOUT_SEC = 240


def _load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _any_salvage_report(workdir: Path) -> bool:
    rep = workdir / "reports"
    if not rep.exists() or not rep.is_dir():
        return False
    for p in sorted(rep.glob("salvage_*.json")):
        if p.is_file():
            return True
    return False


def _any_shard_recipe_report(workdir: Path) -> bool:
    rep = workdir / "reports"
    if not rep.exists() or not rep.is_dir():
        return False
    for p in sorted(rep.glob("hero_shard_recipe_*.json")):
        if p.is_file():
            return True
    return False


@pytest.mark.slow_io
@pytest.mark.xdist_group(name="heavy_io")
def test_demo_new_player_60s_gear_loop_v1(tmp_path: Path) -> None:
    wd = tmp_path / "demo"
    wd.mkdir(parents=True, exist_ok=True)

    # CLI smoke: must complete without errors.
    cmd = [
        sys.executable,
        "-m",
        "tools.demo_new_player_60s",
        "--workdir",
        str(wd),
        "--seed",
        "1",
        "--season_length_ticks",
        "80",
        "--include_gear_loop",
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=_GEAR_LOOP_TIMEOUT_SEC)
    assert r.returncode == 0, r.stderr

    # Evidence: at least one salvage report and at least one shard-recipe report were produced.
    assert _any_salvage_report(wd) is True
    assert _any_shard_recipe_report(wd) is True
