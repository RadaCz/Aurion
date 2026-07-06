"""IMPLEMENTATION_TODO_v2 static contracts — I18N2 through DOC2."""

from __future__ import annotations

from pathlib import Path

from tests.play_client_src import WEB, play_client_bundle, play_client_js

ROOT = Path(__file__).resolve().parents[1]
TODO = ROOT / "docs" / "product" / "IMPLEMENTATION_TODO_v2.md"
ROADMAP = ROOT / "docs" / "product" / "ROADMAP.md"
GDD = ROOT / "docs" / "product" / "GDD_ALIGNMENT.md"
ATTENTION = WEB / "js" / "attention.js"
REPORTS = WEB / "js" / "reports.js"
VILLAGE = WEB / "js" / "village.js"
COACH = WEB / "js" / "coach.js"
RAILS = WEB / "js" / "shell_rails.js"
PLAY = WEB / "play.html"
INDEX = ROOT / "aurion_web" / "index.html"
EN = WEB / "i18n" / "en.js"
CS = WEB / "i18n" / "cs.js"
STATUS = ROOT / "game" / "mvp" / "status_cli.py"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_i18n2_attention_daily_keys_no_hardcoded_cs():
    src = _read(ATTENTION)
    assert 't("daily.loop"' in src
    assert 't("daily.resetIn"' in src
    assert 't("daily.cliff"' in src
    assert 't("daily.tomorrowDefault"' in src
    assert "Denní smyčka" not in src
    assert "Nezavírej" not in src
    en = _read(EN)
    cs = _read(CS)
    for key in (
        "daily.loop",
        "daily.resetIn",
        "daily.rewardReady",
        "daily.tasks",
        "daily.reward",
        "daily.cliff",
        "daily.whyReturn",
        "daily.tomorrow",
        "daily.tomorrowDefault",
        "daily.offlineHint",
        "daily.dungeonHint",
        "daily.sessionSummary",
    ):
        assert key in en, f"en.js missing {key}"
        assert key in cs, f"cs.js missing {key}"


def test_hp1_playtest_strip_testids():
    html = _read(PLAY)
    bundle = play_client_bundle()
    for tid in ("retention-strip", "social-strip", "act-badge", "retention-daily-card"):
        assert f'data-testid="{tid}"' in html or f'data-testid="{tid}"' in bundle


def test_hp2_combat_loot_toast_wired():
    src = _read(REPORTS)
    assert "detectCombatLootToast" in src
    assert "aurion.last_loast_toast_id" in src
    assert "formatLootChips" in src
    assert "detectReportsAttention" in src


def test_all1_alliance_badge_hud():
    src = _read(COACH)
    assert "renderAllianceBadge" in src
    assert 'dataset.testid="alliance-badge"' in src
    assert "S.status.alliance" in src or "status.alliance" in src
    en = _read(EN)
    cs = _read(CS)
    assert "alliance.badgeHint" in en and "alliance.badgeHint" in cs


def test_r2_research_chip_queue_label():
    src = _read(VILLAGE)
    assert "resolveLabel(rq[0])" in src
    status = _read(STATUS)
    assert '"label_key"' in status
    assert "research_queue" in status


def test_sea1_season_strip_on_boot_without_village_gate():
    src = _read(RAILS)
    coach = _read(ROOT / "aurion_web" / "js" / "coach.js")
    play = _read(PLAY)
    assert "compactSeasonStripHtml" in src
    assert "allianceSeasonSurface" in src
    assert 'data-testid="season-compact-strip"' in src
    assert "renderSeasonHudPill" in coach
    assert 'data-testid="season-hud-pill"' in play


def test_p52_portal_studio_templates_cta():
    html = _read(INDEX)
    assert 'data-testid="portal-studio-templates"' in html
    assert 'href="/studio/"' in html


def test_hp_auto_playtest_wiring_module():
    wiring = ROOT / "tests" / "test_human_playtest_wiring_v1.py"
    assert wiring.is_file()
    src = _read(wiring)
    assert "PLAY_SHELL_TESTIDS" in src
    assert "retention-strip" in src


def test_doc2_roadmap_phase_and_gdd_rows():
    roadmap = _read(ROADMAP)
    gdd = _read(GDD)
    assert "Phase 1" in roadmap
    assert "4.7" in roadmap or "IMPLEMENTATION_TODO v2" in roadmap
    assert "Alliance" in gdd or "alliance" in gdd.lower()
    assert "Research" in gdd or "research" in gdd.lower()
    assert "IMPLEMENTATION_TODO v2" in roadmap or "human playtest v669" in roadmap.lower()
