"""Current documentation set — must exist and must not hardcode v666 as live version."""

from __future__ import annotations

from pathlib import Path

from tools.version_truth_v1 import read_current_version

ROOT = Path(__file__).resolve().parents[1]

CANONICAL_DOCS = (
    "docs/README.md",
    "docs/STATUS.md",
    "docs/product/CURRENT_SCOPE.md",
    "docs/operations/WINDOWS.md",
    "PLAYER_CANONICAL_ENTRYPOINT.md",
    ".gitignore",
)


def test_canonical_doc_set_exists():
    for rel in CANONICAL_DOCS:
        assert (ROOT / rel).is_file(), rel


def test_start_here_points_to_doc_map():
    doc = (ROOT / "docs/START_HERE.md").read_text(encoding="utf-8")
    assert "docs/README.md" in doc or "README.md" in doc
    assert "CURRENT_SCOPE" in doc
    assert "v666" not in doc.lower() or "not frozen" in doc.lower() or "redirect" in doc.lower()


def test_readme_reflects_current_version():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    ver = read_current_version(root=ROOT)
    assert ver in readme or "VERSION.txt" in readme
    assert "v666 Open Alpha candidate" not in readme


def test_current_scope_labels_deferred_systems():
    scope = (ROOT / "docs/product/CURRENT_SCOPE.md").read_text(encoding="utf-8")
    assert "Deferred" in scope or "deferred" in scope
    assert "DAO" in scope
    assert "aurion_web/play.html" in scope


def test_status_is_short():
    status = (ROOT / "docs/STATUS.md").read_text(encoding="utf-8")
    assert len(status.splitlines()) <= 120
    assert "502" in status or "play_launcher" in status
