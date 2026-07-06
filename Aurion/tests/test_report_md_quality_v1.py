"""Patch 658 — Report markdown quality tests.

If a report .md doesn't exist yet (demo not run), the test is lenient —
it checks the tool runs without error rather than requiring files to exist.
"""
from __future__ import annotations
import pytest
from pathlib import Path
from tools.report_md_quality_v1 import run_check, ROOT, _REPORTS_DIR


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    rp = tmp_path_factory.mktemp("md_q_658") / "report.json"
    return run_check(report_path=rp)


def test_report_md_quality_tool_runs_v1(_result):
    assert isinstance(_result, dict)
    assert "schema" in _result
    assert _result["schema"] == "report_md_quality_v1"


def test_report_md_quality_has_results_list_v1(_result):
    assert isinstance(_result.get("results"), list)


def test_report_md_quality_no_utf8_errors_v1(_result):
    utf8_errors = [
        r for r in _result["results"]
        if any("UTF-8" in str(i) for i in r.get("issues", []))
    ]
    assert utf8_errors == [], f"UTF-8 errors in: {[r['slug'] for r in utf8_errors]}"


def test_report_md_quality_reports_dir_exists_v1():
    assert _REPORTS_DIR.exists(), f"reports/ dir missing at {_REPORTS_DIR}"
