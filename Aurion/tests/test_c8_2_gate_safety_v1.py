"""C8.2.1 — browser gate env isolation and safe directory cleanup."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_gate_env_restored_after_pass(tmp_path: Path, monkeypatch):
    # monkeypatch (not raw os.environ writes) so these values are restored at
    # teardown EVEN WHEN this test skips below — otherwise AURION_WEB_CORS_ORIGINS
    # and AURION_AUTOTICK_ON_COMMAND leaked into the rest of the suite and broke
    # unrelated CORS-origin + battle-determinism tests. The assertions still prove
    # the gate itself preserves pre-existing env values.
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "gate_test_before")
    monkeypatch.setenv("AURION_AUTOTICK_ON_COMMAND", "gate_test_tick")
    monkeypatch.setenv("AURION_WEB_CORS_ORIGINS", "http://gate-test.local")
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            p.chromium.launch().close()
    except Exception:
        pytest.skip("Playwright/Chromium not available")
    from tools.c8_2_defense_browser_gate_v1 import run_c8_2_defense_browser_gate

    run_c8_2_defense_browser_gate(workdir=tmp_path / "env_pass", headless=True)
    assert os.environ.get("AURION_DEV_ALLOW_NO_AUTH") == "gate_test_before"
    assert os.environ.get("AURION_AUTOTICK_ON_COMMAND") == "gate_test_tick"
    assert os.environ.get("AURION_WEB_CORS_ORIGINS") == "http://gate-test.local"


def test_gate_env_restored_after_error(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "gate_err_before")
    monkeypatch.setattr(
        "tools.c8_2_defense_browser_gate_v1._boot_game",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("forced_gate_fail")),
    )
    from tools.c8_2_defense_browser_gate_v1 import run_c8_2_defense_browser_gate

    doc = run_c8_2_defense_browser_gate(workdir=tmp_path / "env_fail", headless=True)
    assert doc.get("verdict") != "C8_2_DEFENSE_BROWSER_PASS"
    assert os.environ.get("AURION_DEV_ALLOW_NO_AUTH") == "gate_err_before"


def test_gate_reset_marked_game_dir(tmp_path: Path):
    from tools.c8_2_defense_browser_gate_v1 import (
        _GATE_GAME_MARKER,
        _GATE_WORKSPACE_MARKER,
        _prepare_gate_workspace,
        reset_gate_game_dir,
    )

    root, gwd, _shots = _prepare_gate_workspace(tmp_path / "safe_ok")
    (gwd / "world.json").write_text("{}", encoding="utf-8")
    reset_gate_game_dir(gwd, root)
    assert (gwd / _GATE_GAME_MARKER).is_file()
    assert not (gwd / "world.json").exists()


def test_gate_refuses_unmarked_game_dir(tmp_path: Path):
    from tools.c8_2_defense_browser_gate_v1 import (
        _GATE_WORKSPACE_MARKER,
        _prepare_gate_workspace,
        reset_gate_game_dir,
    )

    root, gwd, _shots = _prepare_gate_workspace(tmp_path / "unmarked")
    bad = root / "game2"
    bad.mkdir()
    (root / _GATE_WORKSPACE_MARKER).write_text("c82_gate_workspace_v1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing_gate_game_marker"):
        reset_gate_game_dir(bad, root)
    # original marked dir still valid
    reset_gate_game_dir(gwd, root)


def test_gate_refuses_outside_temp_root(tmp_path: Path):
    from tools.c8_2_defense_browser_gate_v1 import _prepare_gate_workspace, reset_gate_game_dir

    root, gwd, _shots = _prepare_gate_workspace(tmp_path / "outside")
    outside = Path(tempfile.mkdtemp(prefix="c82_outside_"))
    try:
        with pytest.raises(ValueError, match="path_outside_gate_temp_root"):
            reset_gate_game_dir(outside, root)
    finally:
        outside.rmdir()
    reset_gate_game_dir(gwd, root)


def test_c8_i18n_delta_defense_only():
    """Committed C8 defense i18n delta only — ignores dirty worktree owner keys."""
    import subprocess

    from tests._helpers.git_rev import git_rev_exists

    if not git_rev_exists("f4ab777", ROOT):
        pytest.skip("historical C8 commit unavailable in imported repo history")

    base = "f4ab777^"
    for lang in ("en", "cs"):
        parent = subprocess.check_output(
            ["git", "show", f"{base}:aurion_web/i18n/{lang}.js"], cwd=ROOT,
        ).decode("utf-8").splitlines()
        committed = subprocess.check_output(
            ["git", "show", f"f4ab777:aurion_web/i18n/{lang}.js"], cwd=ROOT,
        ).decode("utf-8").splitlines()
        pmap = {l.split(":", 1)[0].strip().strip('"'): l for l in parent if '":' in l and l.strip().startswith('"')}
        cmap = {l.split(":", 1)[0].strip().strip('"'): l for l in committed if '":' in l and l.strip().startswith('"')}
        added = set(cmap) - set(pmap)
        changed = {k for k in set(cmap) & set(pmap) if cmap[k] != pmap[k]}
        assert added, lang
        assert all(k.startswith("defense.") for k in added), sorted(added - {k for k in added if k.startswith("defense.")})
        assert not changed, sorted(changed)
