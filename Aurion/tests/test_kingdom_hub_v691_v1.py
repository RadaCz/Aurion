"""Kingdom hub v691 — intuitive meta surfacing via dock tab."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"

KINGDOM_I18N = (
    "tab.kingdom",
    "kingdom.hubTitle",
    "kingdom.hubHint",
    "kingdom.hubModalTitle",
    "kingdom.viaTab",
    "kingdom.cardAlliance",
    "kingdom.cardSeason",
    "kingdom.cardDungeon",
    "kingdom.cardRally",
    "kingdom.cardQuests",
    "kingdom.cardMarket",
    "kingdom.cardSocial",
    "kingdom.cardDungeonShort",
)


def _read(rel: str) -> str:
    p = WEB / rel
    assert p.is_file(), f"missing {rel}"
    return p.read_text(encoding="utf-8")


def test_play_html_kingdom_hub_script():
    html = _read("play.html")
    version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
    assert f"js/kingdom_hub.js?v={version}" in html
    assert 'data-testid="nav-kingdom-btn"' in html
    assert 'data-modal="kingdom"' in html


def test_kingdom_hub_module():
    js = _read("js/kingdom_hub.js")
    for needle in (
        "openKingdomHubModal",
        "kingdom-hub",
        "kingdom-card-alliance",
        "kingdomHubOpenDungeon",
        "kingdomHubOpenRally",
    ):
        assert needle in js


def test_app_switch_tab_kingdom():
    app = _read("js/app.js")
    assert 'name==="kingdom"' in app
    assert "openKingdomHubModal" in app
    assert 'm==="kingdom"' in app


def test_next_action_chip_priority():
    chip = _read("js/next_action_chip.js")
    assert "dungeon_suggestion" in chip
    assert "claim_suggestion" in chip
    assert "alliance_join" in chip
    assert 'kind:"dungeon"' in chip


def test_dungeon_key_hud_always():
    exp = _read("js/expedition.js")
    assert "dungeon-key-hud" in exp
    assert "kingdom.cardDungeonShort" in exp
    assert "badge.remove()" not in exp or exp.index("kingdom.cardDungeonShort") < exp.index("badge.remove()") if "badge.remove()" in exp else True


def test_social_rank_hud():
    coach = _read("js/coach.js")
    assert "renderSocialRankHud" in coach
    assert "social-rank-hud" in coach


def test_kingdom_css_and_icon():
    css = _read("aurion-shell.css")
    assert "kingdom-hub-grid" in css
    play_css = _read("play.css")
    assert "ui-ic-tab-kingdom" in play_css


def test_i18n_kingdom_keys():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in KINGDOM_I18N:
        assert f'"{key}"' in en, f"missing en {key}"
        assert f'"{key}"' in cs, f"missing cs {key}"


def test_onboard_step5_kingdom():
    onboard = _read("js/onboard_play.js")
    assert "nav-kingdom-btn" in onboard
    en = _read("i18n/en.js")
    assert "Kingdom" in en.split("onboard.step6")[1][:120]


def test_version_v691():
    assert (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip() == "v708"
    assert "v708" in _read("play.html")
    assert (ROOT / "AURION_VERSION_V708.txt").is_file()
    archived = ROOT / "versions" / "archive" / "AURION_VERSION_V692.txt"
    assert archived.is_file(), "v691 snapshot should live in versions/archive"
