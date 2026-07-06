"""Meta-guards for test suite v2 tier policy."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFTEST = ROOT / "tests" / "conftest.py"


def test_conftest_defines_legacy_and_longrun_lanes():
    src = CONFTEST.read_text(encoding="utf-8")
    assert "--run-legacy" in src
    assert "--run-longrun" in src
    assert "LEGACY_BASENAME_PREFIXES" in src


def test_merged_docs_truth_replaces_v644_v656():
    assert (ROOT / "tests/test_docs_truth_milestones_v1.py").is_file()
    assert not (ROOT / "tests/test_docs_truth_v644.py").is_file()
    assert not (ROOT / "tests/test_docs_truth_v656.py").is_file()


def test_dev_test_runner_exists():
    assert (ROOT / "tools/run_dev_tests_v1.py").is_file()
