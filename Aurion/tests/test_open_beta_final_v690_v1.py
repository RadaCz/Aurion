"""Open Beta 1.0 Final v690 — dungeon hub, alliance wars, season endpoints."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"

DUNGEON_I18N = (
    "dungeon.hubTitle",
    "dungeon.hubHint",
    "dungeon.hubModalTitle",
    "dungeon.nearest",
    "dungeon.noPoi",
    "dungeon.scanMap",
    "dungeon.recentRuns",
    "dungeon.noRecent",
    "dungeon.keyTier",
    "dungeon.keysCount",
    "dungeon.noKeys",
    "dungeon.tierAt",
    "dungeon.distance",
    "dungeon.startRun",
    "dungeon.goMap",
    "dungeon.viewReport",
    "dungeon.recentLine",
    "dungeon.suggestRail",
)

ALLIANCE_WARS_I18N = (
    "alliance.warsTitle",
    "alliance.warsTag",
    "alliance.warsEmpty",
    "alliance.warAccept",
    "alliance.warSurrender",
    "alliance.warDefenderTag",
    "alliance.warGoal",
    "alliance.warGoalRaid",
    "alliance.warGoalTile",
    "alliance.warDeclare",
    "alliance.warMissingTag",
    "alliance.warDeclared",
    "alliance.warAccepted",
    "alliance.warSurrendered",
)

SEASON_I18N = (
    "season.victoryMode",
    "season.endCeremony",
    "season.endTease",
)

RAILS_I18N = (
    "rails.social",
    "social.rank",
    "social.rivalNear",
)


def _read(rel: str) -> str:
    p = WEB / rel
    assert p.is_file(), f"missing {rel}"
    return p.read_text(encoding="utf-8")


def test_play_html_loads_dungeon_hub_after_season_hub():
    html = _read("play.html")
    season_idx = html.index("js/season_hub.js")
    dungeon_idx = html.index("js/dungeon_hub.js")
    assert season_idx < dungeon_idx
    version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
    assert f"js/dungeon_hub.js?v={version}" in html


def test_dungeon_hub_module():
    js = _read("js/dungeon_hub.js")
    for needle in (
        "openDungeonHubModal",
        "fetchDungeonNavigator",
        "fetchDungeonRecent",
        "/api/game/dungeons/navigator",
        "dungeon-hub-modal",
        "dungeonSuggestionAction",
    ):
        assert needle in js


def test_alliance_wars_in_hub():
    js = _read("js/alliance_hub.js")
    for needle in (
        "fetchAllianceWars",
        "/api/game/alliance_wars",
        "alliance-wars-section",
        "doAllianceWarDeclare",
        "ALLIANCE_WAR_DECLARE",
        "ALLIANCE_WAR_ACCEPT",
        "ALLIANCE_WAR_SURRENDER",
    ):
        assert needle in js


def test_season_hub_endpoints():
    js = _read("js/season_hub.js")
    assert "/api/game/season/status" in js
    assert "/api/game/season/objectives" in js
    assert "fetchSeasonStatus" in js
    assert "fetchSeasonObjectives" in js


def test_shell_rails_social_and_dungeon():
    js = _read("js/shell_rails.js")
    assert "social-rail-section" in js
    assert "dungeon-suggest-rail" in js
    assert "dungeon.suggestRail" in js


def test_coach_wires_dungeon_key_badge():
    coach = _read("js/coach.js")
    assert "wireDungeonHubUi" in coach
    assert "openDungeonHubModal" in coach


def test_hero_paper_doll_canonical_slots():
    # v711 decision update (owner brief): the engine has exactly THREE hero
    # gear slots (head/body/weapon, hero_gear_state_v1). The v690 six-slot doll
    # invented four phantoms; test_hero_gear_slots_reconciled_v1 locks the
    # full contract.
    army = _read("js/army.js")
    assert "hero-paper-doll" in army
    for slot in ("head", "body", "weapon"):
        assert f'hero-slot-{slot}' in army


def test_i18n_en_v690_keys():
    en = _read("i18n/en.js")
    for key in (*DUNGEON_I18N, *ALLIANCE_WARS_I18N, *SEASON_I18N, *RAILS_I18N, "alliance.joined", "alliance.err"):
        assert f'"{key}"' in en, f"missing en {key}"


def test_aurion_shell_v690_styles():
    css = _read("aurion-shell.css")
    assert "dungeon-hub" in css
    assert "alliance-war-row" in css


def test_version_v690():
    assert (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip() == "v708"
    assert "v708" in _read("play.html")
    assert (ROOT / "AURION_VERSION_V708.txt").is_file()
    archived = ROOT / "versions" / "archive" / "AURION_VERSION_V690.txt"
    assert archived.is_file(), "v690 snapshot should live in versions/archive"
