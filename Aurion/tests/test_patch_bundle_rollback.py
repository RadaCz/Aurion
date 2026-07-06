from __future__ import annotations

from pathlib import Path

from aurion.tools.patch_bundle_apply import apply_patch_bundle, capture_patch_backup, rollback_patch_backup


def test_patch_bundle_rollback_restores_originals(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    (repo_root / "aurion_core").mkdir(parents=True, exist_ok=True)

    a = repo_root / "aurion_core" / "a.txt"
    b = repo_root / "aurion_core" / "b.txt"
    a.write_text("A0", encoding="utf-8")
    b.write_text("B0", encoding="utf-8")

    bundle = {
        "writes": [
            {"path": "aurion_core/a.txt", "content": "A1", "encoding": "utf-8"},
            {"path": "aurion_core/new.txt", "content": "N1", "encoding": "utf-8"},
        ],
        "deletes": [{"path": "aurion_core/b.txt"}],
    }

    backup = capture_patch_backup(repo_root=repo_root, bundle=bundle, scopes=["aurion_core/"], forbidden=[])
    _ = apply_patch_bundle(repo_root=repo_root, bundle=bundle, scopes=["aurion_core/"], forbidden=[])

    assert a.read_text(encoding="utf-8") == "A1"
    assert not b.exists()
    assert (repo_root / "aurion_core" / "new.txt").exists()

    rollback_patch_backup(repo_root=repo_root, backup=backup)

    assert a.read_text(encoding="utf-8") == "A0"
    assert b.read_text(encoding="utf-8") == "B0"
    assert not (repo_root / "aurion_core" / "new.txt").exists()
