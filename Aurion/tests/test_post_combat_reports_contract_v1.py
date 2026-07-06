"""Post-combat Reports flow — static/play-html contract (v706+)."""

from __future__ import annotations

from pathlib import Path

from tests.play_client_src import play_client_bundle, play_client_js

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"

POST_COMBAT_I18N = (
    "onboard.step5",
    "reports.viewBattleReport",
    "reports.postCombatNudge",
    "reports.postCombatChipHint",
    "reports.newBadge",
)


def _read(rel: str) -> str:
    p = WEB / rel
    assert p.is_file(), f"missing {rel}"
    return p.read_text(encoding="utf-8")


def test_reports_js_nudge_post_combat():
    js = _read("js/reports.js")
    for needle in (
        "function nudgePostCombatReports",
        "window.nudgePostCombatReports=nudgePostCombatReports",
        "post-replay-reports-cta",
        "post-replay-claim-cta",
        "reportitem-new",
        "reports-newest-combat",
        "REPORTS_NEW_KEY",
    ):
        assert needle in js


def test_combat_js_replay_report_cta():
    js = _read("js/combat.js")
    assert 'data-testid="replay-view-report"' in js
    assert "closeReplayModalAndOpenReports" in js
    assert "nudgePostCombatReports" in js


def test_shell_view_victory_report():
    js = _read("js/shell.js")
    assert "function viewVictoryReport" in js
    assert "window.viewVictoryReport=viewVictoryReport" in js
    assert 'data-testid="victory-view-report"' in js
    assert "switchTab('reports')" in js or 'switchTab("reports")' in js


def test_play_bundle_wires_post_combat_reports():
    bundle = play_client_js()
    assert "nudgePostCombatReports" in bundle
    assert "viewVictoryReport" in bundle
    assert 'data-testid="replay-view-report"' in bundle
    assert 'data-testid="victory-view-report"' in bundle


def test_reports_new_styling_hooks():
    css = _read("play.css") + _read("play-uix.css")
    for needle in (
        "reports-new-pulse",
        "reportitem-new",
        "replay-modal-footer",
        "report-feed-card",
    ):
        assert needle in css


def test_onboard_step5_reports():
    onboard = _read("js/onboard_play.js")
    assert "onboard.step" in onboard
    assert 'data-tab="reports"' in onboard
    assert "reports-newest-combat" in onboard
    assert "reports-new-badge" in onboard
    en = _read("i18n/en.js")
    for key in POST_COMBAT_I18N:
        assert f'"{key}"' in en, f"missing en {key}"
    assert "battle report" in en.split('"onboard.step5"')[1][:120].lower()


def test_next_action_chip_claim_before_reports():
    chip = _read("js/next_action_chip.js")
    claim = chip.index('id==="claim_reward"')
    reports = chip.index('tab:"reports"')
    guide = chip.index('kind:"guide"')
    assert claim < reports < guide
    assert "flowPrimaryAction" in chip


def test_combat_replay_human_readable():
    js = _read("js/combat.js")
    assert "replayEffectLine" in js
    assert "combat.replayEffectDamage" in js
    assert "JSON.stringify(ev)" not in js.split("function replayEventLine")[1].split("function ")[0]


def test_reports_feed_card_markup():
    js = _read("js/reports.js")
    assert "report-feed-card" in js
    assert "reportFeedCardHtml" in js
    html = _read("play.html")
    assert 'data-testid="reports-new-badge"' in html
    assert 'id="rBadge"' in html
    assert "reports.js" in html
