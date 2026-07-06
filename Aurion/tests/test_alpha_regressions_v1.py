"""Patch 702 — P0/P1 Regression Lock tests."""
from __future__ import annotations
import pytest
from pathlib import Path
from tools.alpha_regression_ledger_v1 import validate_ledger, parse_ledger, _LEDGER

ROOT = Path(__file__).resolve().parents[1]


def test_alpha_regression_ledger_exists_v1():
    assert _LEDGER.exists(), "ALPHA_REGRESSION_LEDGER.md must exist"


def test_alpha_regression_ledger_documents_rule_v1():
    text = _LEDGER.read_text(encoding="utf-8")
    assert "regression test" in text.lower()
    assert "P0" in text and "P1" in text


def test_alpha_regression_ledger_validates_v1(tmp_path):
    doc = validate_ledger(report_path=tmp_path / "ledger.json")
    assert doc["ok"], f"ledger validation failed: {doc['errors']}"


def test_alpha_regression_template_row_ignored_v1():
    text = _LEDGER.read_text(encoding="utf-8")
    rows = parse_ledger(text)
    assert all(not r["bug_id"].upper().startswith("EXAMPLE") for r in rows)


def test_alpha_regression_fixed_p0p1_have_existing_tests_v1(tmp_path):
    doc = validate_ledger(report_path=tmp_path / "ledger.json")
    # Every fixed P0/P1 listed must reference an existing test (enforced by validator)
    assert doc["ok"]
    for err in doc["errors"]:
        assert "does not exist" not in err


def test_alpha_regression_parse_handles_fixed_row_v1():
    sample = (
        "| bug_id | severity | title | regression_test | status |\n"
        "|--------|----------|-------|-----------------|--------|\n"
        "| BUG-1 | P0 | crash | tests/test_dao_basic_contract_v1.py | fixed |\n"
    )
    rows = parse_ledger(sample)
    assert len(rows) == 1
    assert rows[0]["bug_id"] == "BUG-1"
    assert rows[0]["status"] == "fixed"
