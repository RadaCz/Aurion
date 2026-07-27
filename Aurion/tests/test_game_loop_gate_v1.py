"""Patch 720 — Game Loop Gate tests."""
from __future__ import annotations
import pytest
from tests._helpers.cmd_text import read_root_cmd, root_cmd_exists
from tools.game_loop_gate_v1 import run_gate

# The module fixture boots an HTTP server and runs the full game-loop gate (incl. the research-progression
# contract, which round-trips a live server). Pin the whole module to the heavy_io worker so it serialises
# with the other browser/HTTP-heavy tests instead of racing them under `-n auto` (713_research flaked on a
# transient connection failure otherwise; it passes in zero-contention isolation).
pytestmark = [pytest.mark.xdist_group(name="heavy_io")]


@pytest.fixture(scope="module")
def _result(tmp_path_factory):
    wd = tmp_path_factory.mktemp("glg_720")
    return run_gate(workdir=wd / "runs", report_path=wd / "gate.json")


def _s(r):
    return {x["slug"]: x for x in r["results"]}


def test_glg_village_economy_v1(_result):
    assert _s(_result)["711_village_economy"]["ok"], _s(_result)["711_village_economy"]["failed_checks"]


def test_glg_building_queue_v1(_result):
    assert _s(_result)["712_building_queue"]["ok"], _s(_result)["712_building_queue"]["failed_checks"]


def test_glg_research_v1(_result):
    assert _s(_result)["713_research"]["ok"], _s(_result)["713_research"]["failed_checks"]


def test_glg_crafting_loop_v1(_result):
    assert _s(_result)["714_crafting_loop"]["ok"], _s(_result)["714_crafting_loop"]["failed_checks"]


def test_glg_hero_role_v1(_result):
    assert _s(_result)["715_hero_role"]["ok"], _s(_result)["715_hero_role"]["failed_checks"]


def test_glg_gear_squad_v1(_result):
    assert _s(_result)["716_gear_squad"]["ok"], _s(_result)["716_gear_squad"]["failed_checks"]


def test_glg_dungeon_report_v1(_result):
    assert _s(_result)["717_dungeon_report"]["ok"], _s(_result)["717_dungeon_report"]["failed_checks"]


def test_glg_pvp_duel_v1(_result):
    assert _s(_result)["718_pvp_duel"]["ok"], _s(_result)["718_pvp_duel"]["failed_checks"]


def test_glg_map_guidance_v1(_result):
    assert _s(_result)["719_map_guidance"]["ok"], _s(_result)["719_map_guidance"]["failed_checks"]


def test_glg_verdict_pass_v1(_result):
    assert _result["verdict"] == "GAME_LOOP_GATE_PASS", f"failed={_result['failed_slugs']}"


def test_glg_cmd_launcher_exists_v1():
    assert root_cmd_exists("RUN_GAME_LOOP_GATE.cmd")
    assert "game_loop_gate_v1.py" in read_root_cmd("RUN_GAME_LOOP_GATE.cmd")
