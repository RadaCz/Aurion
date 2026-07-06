from __future__ import annotations

from pathlib import Path

from game.mvp.tick_runner import init_workdir


def test_init_workdir_creates_reports_dir(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    assert (tmp_path / "reports").is_dir(), "init_workdir must create reports/ directory deterministically"
