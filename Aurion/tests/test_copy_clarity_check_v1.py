"""Patch 654 — Copy Clarity static checks."""
from __future__ import annotations
import pytest
from pathlib import Path
from tools.copy_clarity_check_v1 import run_check


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    rp = tmp_path_factory.mktemp("copy_654") / "report.json"
    return run_check(report_path=rp)


def test_copy_clarity_portal_index_v1(_result):
    r = {x["slug"]: x for x in _result["results"]}
    assert r["portal_index"]["ok"], r["portal_index"]["issues"]


def test_copy_clarity_game_ui_v1(_result):
    r = {x["slug"]: x for x in _result["results"]}
    assert r["game_ui_index"]["ok"], r["game_ui_index"]["issues"]


def test_copy_clarity_studio_products_v1(_result):
    r = {x["slug"]: x for x in _result["results"]}
    assert r["studio_products"]["ok"], r["studio_products"]["issues"]


def test_copy_clarity_tg_mini_app_v1(_result):
    r = {x["slug"]: x for x in _result["results"]}
    assert r["tg_mini_app"]["ok"], r["tg_mini_app"]["issues"]


def test_copy_clarity_all_pages_pass_v1(_result):
    assert _result["ok"], f"failed pages: {_result['failed']}"
