"""game_selfcheck must run end-to-end (regression for the game.mvp.cli import drift)."""

from pathlib import Path

from tools.game_selfcheck import main


def test_game_selfcheck_runs(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    rc = main(["--workdir", str(tmp_path / "gw"), "--ticks", "2"])
    assert rc == 0, "tools.game_selfcheck must exit 0 (init + tick + server boot + status)"
