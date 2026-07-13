"""Reports feed verdict-badge guards (2026-07-13 visibility-of-depth arc).

Owner directive: existing depth reads flat. Battle reports carried win/loss
info only in the card border colour and a stripped headline prefix — the
verdict was invisible on a scroll.

Fix: colour-typed verdict badge (VICTORY green / DEFEAT red) in the report
headline row, matching the grammar of army roles / expedition tiers /
village role badges / hero classes / gear tiers.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_REPORTS_JS = ROOT / "aurion_web" / "js" / "reports.js"
_PLAY_CSS = ROOT / "aurion_web" / "play.css"
_EN = ROOT / "aurion_web" / "i18n" / "en.js"
_CS = ROOT / "aurion_web" / "i18n" / "cs.js"


def test_reports_verdict_helper_exists_v1() -> None:
    src = _REPORTS_JS.read_text(encoding="utf-8")
    assert "function reportVerdictBadgeHtml(" in src, "reportVerdictBadgeHtml helper missing"


def test_reports_verdict_helper_used_in_card_v1() -> None:
    src = _REPORTS_JS.read_text(encoding="utf-8")
    assert "reportVerdictBadgeHtml(it)" in src, "helper must be called from reportFeedCardHtml"


def test_reports_verdict_i18n_keys_present_en_cs_v1() -> None:
    en = _EN.read_text(encoding="utf-8")
    cs = _CS.read_text(encoding="utf-8")
    for key in ("reports.verdictBadge.victory", "reports.verdictBadge.defeat"):
        assert key in en, f"EN i18n missing {key!r}"
        assert key in cs, f"CS i18n missing {key!r}"


def test_reports_verdict_css_defined_v1() -> None:
    css = _PLAY_CSS.read_text(encoding="utf-8")
    assert ".report-verdict-badge" in css, "base .report-verdict-badge missing"
    for cls in (".report-verdict-badge-victory", ".report-verdict-badge-defeat"):
        assert cls in css, f"CSS class {cls} missing"


def test_reports_verdict_helper_uses_i18n_not_literals_v1() -> None:
    src = _REPORTS_JS.read_text(encoding="utf-8")
    start = src.find("function reportVerdictBadgeHtml(")
    end = src.find("\nfunction ", start + 1)
    body = src[start:end]
    for literal in ('"VICTORY"', '"DEFEAT"', "'VICTORY'", "'DEFEAT'"):
        assert literal not in body, f"literal {literal!r} in helper — copy must come from i18n"
