from __future__ import annotations

from pathlib import Path


def test_derive_safe_work_root_moves_nested_workroot_outside_repo(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir(parents=True, exist_ok=True)
    requested = repo_root / "_aurion_work_root"
    requested.mkdir(parents=True, exist_ok=True)

    from tools.game_export_e2e_proof import _derive_safe_work_root

    safe = _derive_safe_work_root(repo_root=repo_root, requested_work_root=requested)

    assert safe == (repo_root.parent / (requested.name + "__e2e"))
    # Ensure the derived path is outside the repo.
    assert repo_root not in safe.resolve().parents


def test_derive_safe_work_root_keeps_external_workroot(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir(parents=True, exist_ok=True)
    requested = tmp_path / "_aurion_work_root"
    requested.mkdir(parents=True, exist_ok=True)

    from tools.game_export_e2e_proof import _derive_safe_work_root

    safe = _derive_safe_work_root(repo_root=repo_root, requested_work_root=requested)
    assert safe == requested
