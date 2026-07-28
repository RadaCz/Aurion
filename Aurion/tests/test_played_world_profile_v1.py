"""Played-world profile must turn dungeon/key/hero/research ON without touching DEFAULTS."""

from __future__ import annotations

from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir
from game.mvp.world_config import DEFAULTS, load_world_config
from tools.apply_played_world_profile_v1 import (
    apply_played_world_profile,
    played_profile_flags,
)

pytestmark = [pytest.mark.product]


def test_defaults_stay_off_for_goldens():
    dng = DEFAULTS.get("dungeon") if isinstance(DEFAULTS.get("dungeon"), dict) else {}
    pve = DEFAULTS.get("pve") if isinstance(DEFAULTS.get("pve"), dict) else {}
    research = DEFAULTS.get("research") if isinstance(DEFAULTS.get("research"), dict) else {}
    assert dng.get("run_enabled") is False
    assert dng.get("hero_model_enabled") is False
    assert pve.get("require_dungeon_key") is False
    assert research.get("enable_effect_hooks") is False


def test_apply_played_world_profile_enables_flags(tmp_path: Path):
    gwd = tmp_path / "game_work"
    gwd.mkdir(parents=True)
    init_workdir(str(gwd), seed=7, season_length_ticks=200)
    before = played_profile_flags(load_world_config(str(gwd)))
    assert before["run_enabled"] is False

    cfg = apply_played_world_profile(gwd)
    flags = played_profile_flags(cfg)
    assert flags["run_enabled"] is True
    assert flags["hero_model_enabled"] is True
    assert flags["require_dungeon_key"] is True
    assert flags["enable_effect_hooks"] is True
    assert flags["vs1_enabled"] is True
    assert (gwd / "ux_config.json").is_file()

    # DEFAULTS dict itself must remain untouched.
    test_defaults_stay_off_for_goldens()


def test_serve_and_smoke_uses_shared_profile():
    src = (Path(__file__).resolve().parents[1] / "tools" / "serve_and_smoke_v1.py").read_text(
        encoding="utf-8"
    )
    assert "apply_played_world_profile" in src
