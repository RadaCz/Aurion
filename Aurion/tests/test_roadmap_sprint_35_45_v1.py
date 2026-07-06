"""Roadmap sprint 3.5 / 4.4 / 4.5 static contracts."""

from __future__ import annotations

from pathlib import Path

from tests.play_client_src import play_client_js

ROOT = Path(__file__).resolve().parents[1]
BUILDINGS = ROOT / "aurion_web" / "assets" / "buildings"
PRODUCTION_FIELDS = ("lumberyard", "clay_pit", "iron_mine", "crop_field")
SHADOW = 'ellipse cx="32" cy="56"'


def test_production_field_svgs_match_art_direction():
    for bid in PRODUCTION_FIELDS:
        for st in ("empty", "l1"):
            svg = (BUILDINGS / f"{bid}_{st}.svg").read_text(encoding="utf-8")
            assert SHADOW in svg, f"{bid}_{st} missing shared footprint shadow"
            assert "#0a0a12" in svg, f"{bid}_{st} missing ink stroke"
            assert 'fill="#334"' not in svg, f"{bid}_{st} still placeholder"


def test_army_hero_gear_section_wired():
    src = play_client_js()
    assert 'dataset.testid="army-hero-gear"' in src
    assert "salvage_suggestion" in src and "craft_suggestion" in src
    assert "army.heroGearTitle" in src
    assert 'dataset.testid="army-salvage-chip"' in src
    assert 'dataset.testid="army-craft-chip"' in src
    assert "openGearFlowAction" in src


def test_village_research_and_gear_links_wired():
    src = play_client_js()
    assert 'data-testid="village-research-chip"' in src
    assert "research_queue" in src and "research_active" in src
    assert 'data-testid="village-gear-flow-link"' in src


def test_reports_empty_state_flow_cta():
    src = play_client_js()
    assert 'dataset.testid="reports-empty"' in src
    assert 'data-testid="reports-empty-cta"' in src
    assert "resolveLabel(primary)" in src
    assert "player_flow" in src
    assert 'dataset.testid="reports-battle-recap"' in src
    assert "reports.battleRecap" in src
