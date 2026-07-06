"""Repo hygiene: no root runtime junk; gitignore present."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FORBIDDEN_ROOT_FILES = (
    "_pid.txt",
    "_beta.json",
)


def test_gitignore_exists():
    assert (ROOT / ".gitignore").is_file()
    body = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "__pycache__" in body
    assert ".pytest_cache" in body


def test_no_root_runtime_artifacts():
    for name in FORBIDDEN_ROOT_FILES:
        assert not (ROOT / name).exists(), f"remove committed/runtime file: {name}"


def test_reports_readme_exists():
    assert (ROOT / "reports/README.md").is_file()
