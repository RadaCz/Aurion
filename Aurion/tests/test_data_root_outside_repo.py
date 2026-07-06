from __future__ import annotations

import os
from pathlib import Path


def test_default_data_root_is_outside_repo(monkeypatch):
    """Lock discipline: by default, Aurion must not write into the repo.

    This test only checks the *default* resolution when AURION_DATA_DIR is not set.
    """
    monkeypatch.delenv("AURION_DATA_DIR", raising=False)

    # Import fresh after env change
    import importlib
    import aurion.config as cfg
    importlib.reload(cfg)

    repo_root = (Path(cfg.__file__).resolve().parents[1]).resolve()
    data_root = cfg.DATA_ROOT.resolve()

    # data_root must not be inside repo_root
    assert repo_root not in data_root.parents and data_root != repo_root, (
        f"DATA_ROOT must be outside repo by default. repo_root={repo_root}, data_root={data_root}"
    )


def test_env_data_root_inside_repo_is_rejected(monkeypatch):
    """If user explicitly sets AURION_DATA_DIR under repo root, hard fail."""
    import pytest
    import aurion.config as cfg

    repo_root = (Path(cfg.__file__).resolve().parents[1]).resolve()
    bad = repo_root / "aurion_data_bad"

    monkeypatch.setenv("AURION_DATA_DIR", str(bad))
    with pytest.raises(RuntimeError):
        # DATA_ROOT is provided via module __getattr__ -> calls _data_root()
        _ = cfg.DATA_ROOT

    # Restore is handled by monkeypatch



def test_repo_guard_blocks_repo_paths():
    import pytest
    from aurion_core.repo_guard import assert_path_not_in_repo
    import aurion.config as cfg

    repo_root = (Path(cfg.__file__).resolve().parents[1]).resolve()
    with pytest.raises(RuntimeError):
        assert_path_not_in_repo(repo_root / "should_not_write_here.json")
