"""Research node tier-badge guards (2026-07-13 CEO delegation, visibility-of-depth).

Owner goal (a): visibility-of-depth follow-ups include research tiers. The
research surface already computes `depth` from the prereq graph
(`research_surface_v1._tech_depth`) but the row/graph rendering shows it
only as a column position. Add a colour-typed tier chip (T1 green base,
T2 blue mid, T3 gold deep) so a scan of the tree reads as a tree.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_RESEARCH_JS = ROOT / "aurion_web" / "js" / "research.js"
_PLAY_CSS = ROOT / "aurion_web" / "play.css"


def test_research_tier_helper_exists_v1() -> None:
    src = _RESEARCH_JS.read_text(encoding="utf-8")
    assert "function researchTierBadgeHtml(" in src, "researchTierBadgeHtml helper missing"


def test_research_tier_wired_in_row_and_graph_v1() -> None:
    src = _RESEARCH_JS.read_text(encoding="utf-8")
    # The helper must be called from BOTH the row list and the graph node list —
    # the two rendering paths a player can meet.
    assert src.count("researchTierBadgeHtml(entry") >= 2, (
        "helper must be called from both row and graph renderers"
    )


def test_research_tier_css_defined_v1() -> None:
    css = _PLAY_CSS.read_text(encoding="utf-8")
    assert ".research-tier-badge" in css, "base .research-tier-badge missing"
    for cls in (
        ".research-tier-badge-t1",
        ".research-tier-badge-t2",
        ".research-tier-badge-t3",
    ):
        assert cls in css, f"CSS class {cls} missing"


def test_research_tier_helper_uses_no_literals_v1() -> None:
    src = _RESEARCH_JS.read_text(encoding="utf-8")
    start = src.find("function researchTierBadgeHtml(")
    end = src.find("\nfunction ", start + 1)
    body = src[start:end]
    for literal in ('"T1"', '"T2"', '"T3"', '"TIER"'):
        assert literal not in body, f"literal {literal!r} in helper — copy must come from i18n"
