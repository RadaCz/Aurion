"""Patch 650 — Game MVP Matrix hard gate tests."""
from __future__ import annotations
import pytest
from pathlib import Path
from tools.game_mvp_matrix_v1 import run_matrix


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("mvp_matrix_650")
    rp = wd / "game_mvp_matrix_650.json"
    return run_matrix(workdir=wd / "runs", report_path=rp)


def test_game_mvp_matrix_village_loop(_result):
    slugs = {r["slug"]: r for r in _result["results"]}
    assert slugs["641_village_loop"]["ok"], slugs["641_village_loop"]["failed_checks"]


def test_game_mvp_matrix_research(_result):
    slugs = {r["slug"]: r for r in _result["results"]}
    assert slugs["642_research"]["ok"], slugs["642_research"]["failed_checks"]


def test_game_mvp_matrix_crafting_shards(_result):
    slugs = {r["slug"]: r for r in _result["results"]}
    assert slugs["643_crafting_shards"]["ok"], slugs["643_crafting_shards"]["failed_checks"]


def test_game_mvp_matrix_hero_basic(_result):
    slugs = {r["slug"]: r for r in _result["results"]}
    assert slugs["644_hero_basic"]["ok"], slugs["644_hero_basic"]["failed_checks"]


def test_game_mvp_matrix_gear_squad(_result):
    slugs = {r["slug"]: r for r in _result["results"]}
    assert slugs["645_gear_squad"]["ok"], slugs["645_gear_squad"]["failed_checks"]


def test_game_mvp_matrix_pve_dungeon(_result):
    slugs = {r["slug"]: r for r in _result["results"]}
    assert slugs["646_pve_dungeon_v2"]["ok"], slugs["646_pve_dungeon_v2"]["failed_checks"]


def test_game_mvp_matrix_pvp_basic(_result):
    slugs = {r["slug"]: r for r in _result["results"]}
    assert slugs["647_pvp_basic"]["ok"], slugs["647_pvp_basic"]["failed_checks"]


def test_game_mvp_matrix_mafia_basic(_result):
    slugs = {r["slug"]: r for r in _result["results"]}
    assert slugs["648_mafia_basic"]["ok"], slugs["648_mafia_basic"]["failed_checks"]


def test_game_mvp_matrix_dao_basic(_result):
    slugs = {r["slug"]: r for r in _result["results"]}
    assert slugs["649_dao_basic"]["ok"], slugs["649_dao_basic"]["failed_checks"]


def test_game_mvp_matrix_all_pass(_result):
    assert _result["ok"], f"failed={_result['failed_slugs']}"
