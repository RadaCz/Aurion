"""Test manifest must include class-based tests (v654): closes the audit blind spot.

tools/tests_manifest.py previously collected only top-level `def test_*`, missing pytest-style
`class Test*: def test_*` methods (e.g. tests/test_command_scripts_v1.py). The manifest is the
forensic source of truth — it must count every test.
"""

from pathlib import Path

from tools.tests_manifest import build_manifest

ROOT = Path(__file__).resolve().parents[1]


def test_class_based_test_file_is_in_manifest():
    manifest = build_manifest(ROOT)
    files = {f["file"] for f in manifest["files"]}
    assert "tests/test_command_scripts_v1.py" in files


def test_class_methods_are_collected_with_qualified_names():
    manifest = build_manifest(ROOT)
    f = next((x for x in manifest["files"] if x["file"] == "tests/test_command_scripts_v1.py"), None)
    assert f is not None
    qualified = [t["function"] for t in f["tests"] if "." in t["function"]]
    assert qualified, "expected Class.method qualified test names"
    assert any(fn.split(".")[-1].startswith("test_") for fn in qualified)


def test_manifest_counts_more_than_top_level_only():
    # Sanity: total entries include the class methods (>2100 with class tests folded in).
    manifest = build_manifest(ROOT)
    total = sum(len(x["tests"]) for x in manifest["files"])
    assert total > 2100
