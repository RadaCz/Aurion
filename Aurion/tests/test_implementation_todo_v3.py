"""IMPLEMENTATION_TODO_v3 static contracts — SKIP1 through DOC3."""

from __future__ import annotations

from pathlib import Path

from tests.play_client_src import WEB, play_client_bundle

ROOT = Path(__file__).resolve().parents[1]
TODO = ROOT / "docs" / "product" / "IMPLEMENTATION_TODO_v3.md"
ROADMAP = ROOT / "docs" / "product" / "ROADMAP.md"
CONFTEST = ROOT / "tests" / "conftest.py"
PLAY = WEB / "play.html"
PLAY_CSS = WEB / "play.css"
ARMY = WEB / "js" / "army.js"
REPORTS = WEB / "js" / "reports.js"
WORLD = WEB / "js" / "world.js"
COACH = WEB / "js" / "coach.js"
ATTENTION = WEB / "js" / "attention.js"
UI_LABELS = ROOT / "clients" / "game_api" / "ui_labels.py"
SOCIAL = ROOT / "game" / "mvp" / "social_surface_v1.py"
PLAYTEST = ROOT / "reports" / "playtests" / "HUMAN_PLAYTEST_2026-06-28.md"
EN = WEB / "i18n" / "en.js"
CS = WEB / "i18n" / "cs.js"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_skip1_conftest_deselects_lanes_not_skip_markers():
    src = _read(CONFTEST)
    assert "items[:] = kept" in src or "items[:] = kept" in src.replace(" ", "")
    assert "pytest.mark.skip(reason=\"longrun skipped" not in src
    assert "pytest.mark.skip(reason=\"legacy twin UI skipped" not in src
    assert "_is_ui_browser_item" in src


def test_vis1_ghost_names_hidden_until_hover():
    css = _read(PLAY_CSS)
    assert ".isoBld.ghost .nm" in css
    assert ".isoBld.ghost:hover .nm" in css


def test_vis2_bigger_bld_sprite_and_plinth_glow():
    css = _read(PLAY_CSS)
    assert ".bld-sprite{width:64px;height:64px" in css.replace(" ", "")
    assert ".isoBld:not(.ghost) .plinth" in css


def test_vis3_map_terrain_tile_classes():
    src = _read(WORLD)
    assert 'classList.add("terrain-"' in src
    css = _read(PLAY_CSS)
    assert ".tile.terrain-plains" in css or ".tile.terrain-forest" in css


def test_vis4_side_rails_max_22pct_desktop():
    css = _read(PLAY_CSS)
    assert "min-width:1280px" in css.replace(" ", "")
    assert "22%" in css


def test_mech1_identity_strip_under_topbar():
    html = _read(PLAY)
    coach = _read(COACH)
    assert 'id="aurionIdentityStrip"' in html
    assert 'data-testid="identity-strip"' in html
    assert "renderIdentityStrip" in coach
    assert "flow.loot_chain" in coach


def test_mech2_gear_roles_use_unitgear_owned_not_fake_split():
    src = _read(ARMY)
    assert "unitgearOwnedTotal" in src
    assert "gearRoleCountsFromStatus" in src
    assert "Math.ceil(total/2)" not in src


def test_mech3_hero_awaken_prominent_when_dormant():
    src = _read(ARMY)
    assert "army-awaken-cta" in src
    assert "neprobuzen" in src
    assert "doRecruitHero" in src


def test_mech4_reports_localize_attack_and_found_village():
    reports = _read(REPORTS)
    labels = _read(UI_LABELS)
    assert "reportActionTypeLabel" in reports
    assert "reportItemTitle" in reports
    assert "reject.cmd.ATTACK" in labels
    assert "quest.q1_found_village" in labels
    assert "enrich_feed_item" in labels


def test_mech5_social_rank_fallback():
    social = _read(SOCIAL)
    attn = _read(ATTENTION)
    assert "Rank #1" in social
    assert "social.rankFallback" in attn
    en = _read(EN)
    cs = _read(CS)
    assert "social.rankFallback" in en and "social.rankFallback" in cs


def test_pt1_playtest_report_exists():
    text = _read(PLAYTEST)
    assert "visual" in text.lower() or "bídn" in text.lower()
    assert "quest" in text.lower()
    assert "raid" in text.lower()


def test_doc3_roadmap_phase_26_and_36():
    roadmap = _read(ROADMAP)
    assert "2.6" in roadmap
    assert "3.6" in roadmap or "IMPLEMENTATION_TODO v3" in roadmap
