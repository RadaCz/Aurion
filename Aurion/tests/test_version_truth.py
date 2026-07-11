"""Version truth: one identifier, dynamic tests (no v666 hardcode)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.version_truth_v1 import read_current_version, root_version_snapshot_path, version_snapshot_filename

ROOT = Path(__file__).resolve().parents[1]

pytestmark = [pytest.mark.contract]


def test_version_txt_exists_and_matches_pattern():
    ver = read_current_version(root=ROOT)
    assert ver.startswith("v")
    assert int(ver.lstrip("v").split(".")[0].split("_")[0]) >= 666


def test_root_snapshot_matches_version_txt():
    ver = read_current_version(root=ROOT)
    snap = root_version_snapshot_path(root=ROOT)
    assert snap.is_file(), f"missing {snap.name}"
    assert ver in snap.read_text(encoding="utf-8")


def test_only_one_root_version_snapshot():
    snaps = sorted(ROOT.glob("AURION_VERSION_V*.txt"))
    assert len(snaps) == 1, f"expected 1 root snapshot, got {[p.name for p in snaps]}"
    assert snaps[0].name == version_snapshot_filename(read_current_version(root=ROOT))


def test_readme_points_at_doc_map_not_v666_only():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/README.md" in readme or "docs/product/CURRENT_SCOPE.md" in readme
    assert "VERSION.txt" in readme


def test_quickstart_version_header_matches_version_txt():
    # First thing an external tester sees; caught stale ("v666") in a live
    # playtest-readiness pass — lock it so it can't silently drift again.
    ver = read_current_version(root=ROOT)
    quickstart = (ROOT / "README_QUICKSTART.txt").read_text(encoding="utf-8")
    assert f"Aurion {ver}" in quickstart, f"README_QUICKSTART.txt header doesn't match {ver}"
