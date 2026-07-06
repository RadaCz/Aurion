from __future__ import annotations

from pathlib import Path


def test_season_trigger_noop_when_not_reached(tmp_path: Path) -> None:
    from aurion_core.canonical_json import canonical_dumps
    from tools.season_trigger_v1 import maybe_trigger_season_end

    (tmp_path / "ops").mkdir(parents=True, exist_ok=True)

    # Minimal world: tick below boundary
    (tmp_path / "world.json").write_text(
        canonical_dumps({"schema": "world_v0", "tick": 1, "params": {"season_id": 0}, "season": {"start_tick": 0, "length_ticks": 10}})
        + "\n",
        encoding="utf-8",
    )
    rep = maybe_trigger_season_end(workdir=str(tmp_path))
    assert rep["ok"] is True
    assert rep["triggered"] is False


def test_season_reset_requires_frozen(tmp_path: Path) -> None:
    from aurion_core.canonical_json import canonical_dumps
    from tools.season_reset_v1 import reset_season

    (tmp_path / "ops").mkdir(parents=True, exist_ok=True)
    (tmp_path / "world.json").write_text(
        canonical_dumps({"schema": "world_v0", "tick": 0, "params": {"season_id": 1}, "frozen": False}) + "\n",
        encoding="utf-8",
    )
    rep = reset_season(workdir=str(tmp_path), reason="test")
    assert rep["ok"] is False
    assert rep["code"] == "world_not_frozen"
