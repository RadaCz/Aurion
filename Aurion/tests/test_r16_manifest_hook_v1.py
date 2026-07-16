"""Round-16 BLOK A2 — pre-commit manifest hook smoke test.

Owner: "4th recidiva of forgetting manifest regen was the last."
This test proves the hook + module contract without actually
mutating .git or running git.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools import manifest_pre_commit_hook as hook


@pytest.mark.t0
def test_r16_hook_module_defines_expected_entrypoints_v1() -> None:
    """Contract: the hook module must expose the entrypoints the
    installed .git/hooks/pre-commit script calls (`--run`) and the
    installer path (`--install-hook`)."""
    assert callable(getattr(hook, "run_hook", None)), (
        "R16-A2 FAIL: manifest_pre_commit_hook.run_hook missing — "
        ".git/hooks/pre-commit invokes it and would crash."
    )
    assert callable(getattr(hook, "install_git_hook", None)), (
        "R16-A2 FAIL: manifest_pre_commit_hook.install_git_hook missing — "
        "no way to (re)install the hook."
    )


@pytest.mark.t0
def test_r16_hook_paths_point_at_repo_v1() -> None:
    """Contract: paths are relative to the actual git root — so the
    hook works both from a fresh clone and after workdir moves."""
    assert hook.REPO_ROOT.is_dir(), (
        f"R16-A2 FAIL: REPO_ROOT resolved to non-dir: {hook.REPO_ROOT!r}"
    )
    assert hook.AURION_ROOT.name == "Aurion", (
        f"R16-A2 FAIL: AURION_ROOT is not the Aurion/ subdir: {hook.AURION_ROOT!r}"
    )
    assert hook.MANIFEST_PATH.name == "TEST_MANIFEST.json", (
        f"R16-A2 FAIL: MANIFEST_PATH does not point at TEST_MANIFEST.json: {hook.MANIFEST_PATH!r}"
    )
    # Hook path should be under .git/hooks/pre-commit
    parts = hook.HOOK_PATH.parts
    assert parts[-3:] == (".git", "hooks", "pre-commit"), (
        f"R16-A2 FAIL: HOOK_PATH not at .git/hooks/pre-commit: {hook.HOOK_PATH!r}"
    )


@pytest.mark.t0
def test_r16_has_staged_test_file_positive_and_negative_v1() -> None:
    """`_has_staged_test_file` must fire for Aurion/tests/*.py and
    NOT for other paths — otherwise the hook either misses regen
    opportunities or runs on every commit (rebuild spam)."""
    rr = hook.REPO_ROOT
    positive = [
        rr / "Aurion" / "tests" / "test_foo.py",
        rr / "Aurion" / "tests" / "test_r16_manifest_hook_v1.py",
    ]
    negative = [
        rr / "Aurion" / "aurion_web" / "js" / "coach.js",   # UI
        rr / "Aurion" / "clients" / "game_api" / "service.py",   # engine
        rr / "Aurion" / "tests" / "TEST_MANIFEST.json",     # manifest itself
        rr / "Aurion" / "tests" / "_helpers" / "game_api_server.py",   # not test_*.py
    ]
    for p in positive:
        assert hook._has_staged_test_file([p]), f"R16-A2 FAIL: {p} should be detected"
    for p in negative:
        assert not hook._has_staged_test_file([p]), f"R16-A2 FAIL: {p} should NOT trigger regen"


@pytest.mark.t0
def test_r16_pre_commit_hook_installed_v1() -> None:
    """The .git/hooks/pre-commit file must exist and contain a
    reference to `manifest_pre_commit_hook`. R16 owner rule: 4th
    recidiva was the last — if the hook file is missing after this
    commit, the standing rule is broken."""
    hook_file = hook.HOOK_PATH
    assert hook_file.is_file(), (
        f"R16-A2 FAIL: pre-commit hook not installed at {hook_file!r}. "
        f"Run: py -m tools.manifest_pre_commit_hook --install-hook"
    )
    content = hook_file.read_text(encoding="utf-8", errors="replace")
    assert "manifest_pre_commit_hook" in content, (
        f"R16-A2 FAIL: pre-commit hook exists but doesn't invoke "
        f"manifest_pre_commit_hook. Content: {content[:200]!r}"
    )
