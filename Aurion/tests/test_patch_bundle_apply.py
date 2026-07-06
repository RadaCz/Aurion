from __future__ import annotations

from pathlib import Path

import pytest

from aurion.tools.patch_bundle_apply import apply_patch_bundle


def test_patch_bundle_apply_writes_and_deletes(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    (repo_root / "aurion_core").mkdir(parents=True, exist_ok=True)

    target = repo_root / "aurion_core" / "hello.txt"
    target.write_text("old", encoding="utf-8")

    bundle = {
        "writes": [{"path": "aurion_core/hello.txt", "content": "new", "encoding": "utf-8"}],
        "deletes": [{"path": "aurion_core/missing.txt"}],
    }

    res = apply_patch_bundle(
        repo_root=repo_root,
        bundle=bundle,
        scopes=["aurion_core/"],
        forbidden=[],
    )

    assert res.writes_applied == 1
    assert res.deletes_applied == 0
    assert (repo_root / "aurion_core" / "hello.txt").read_text(encoding="utf-8") == "new"
    assert list(res.touched_files) == ["aurion_core/hello.txt", "aurion_core/missing.txt"]


def test_patch_bundle_outside_scope_rejected(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()

    bundle = {
        "writes": [{"path": "other/x.txt", "content": "x", "encoding": "utf-8"}],
        "deletes": [],
    }

    with pytest.raises(ValueError):
        apply_patch_bundle(repo_root=repo_root, bundle=bundle, scopes=["aurion_core/"], forbidden=[])
