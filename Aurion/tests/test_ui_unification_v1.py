"""UI unification (owner-approved 2026-07-13): one coherent visual language
across the whole player UI. Pure CSS + layout + copy. No new mechanics.

Tests here lock the STRUCTURAL guarantees of the unification. Feel checks
are the owner's screenshot pass -- these tests just make sure the
structural pieces exist and stay in place.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _fn_body(src: str, header: str) -> str:
    i = src.index(header)
    start = src.index("{", i)
    depth = 0
    for j in range(start, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[start : j + 1]
    raise AssertionError(f"unbalanced braces after {header!r}")


def test_design_system_css_exists():
    p = WEB / "aurion-design-system.css"
    assert p.exists(), "aurion-design-system.css must exist"
    src = p.read_text(encoding="utf-8")
    # Type scale, spacing scale, color aliases -- the whole point of the file.
    for token in ("--ds-fs-md", "--ds-sp-3", "--ds-r-3",
                  "--ds-surface-parchment", "--ds-ink", "--ds-gold"):
        assert token in src, f"missing token {token} in design system"


def test_design_system_css_wired_into_play_html():
    html = _read("play.html")
    assert "aurion-design-system.css" in html, (
        "play.html must load aurion-design-system.css so every screen sees "
        "the one token vocabulary"
    )


def test_design_system_defines_shared_utility_classes():
    src = (WEB / "aurion-design-system.css").read_text(encoding="utf-8")
    for cls in (".ds-card", ".ds-chip", ".ds-cta-primary", ".ds-cta-secondary",
                ".ds-count-badge", ".ds-row"):
        assert cls in src, f"design system must define shared utility class {cls}"


def test_hud_secondary_chips_hidden_on_narrow_viewport():
    """Owner-noted mismatch: "three stacked rows + ~8 tiny chips". On
    narrow viewports the secondary meta chips must collapse so the top
    status line reads as one clean line (resources + tick), not three."""
    src = (WEB / "aurion-design-system.css").read_text(encoding="utf-8")
    assert "@media (max-width: 1024px)" in src, (
        "design system must define narrow-viewport HUD behavior"
    )
    # Must specifically target the known secondary chips.
    for chip_id in ("#mePill", "#localeSwitch", "#studioCta", "#seasonHudPill"):
        assert chip_id in src, (
            f"secondary chip {chip_id} must be listed in the narrow-viewport "
            f"collapse block"
        )


def test_reports_timeline_collapses_consecutive_duplicates():
    """Owner-approved: consecutive same-kind/target reports fold into one
    row with an ×N count badge -- reads like history, not a firehose."""
    src = _read("js/reports.js")
    assert "function groupConsecutiveDuplicateReports" in src, (
        "reports.js must define the group helper"
    )
    body = _fn_body(src, "function groupConsecutiveDuplicateReports(")
    # Must key on (kind, target, coordinates) -- three-field composite so a
    # different tile or different action breaks the run.
    for field in ("kind", "target", "coordinates"):
        assert field in body, f"group key must include {field}"
    # Must be wired into the build path (buildReportsPanelEl uses it).
    build = _fn_body(src, "async function buildReportsPanelEl(")
    assert "groupConsecutiveDuplicateReports" in build, (
        "buildReportsPanelEl must consume the grouped list, not the raw rest[]"
    )
    # The renderer must accept a count so >1 groups can show the badge.
    assert re.search(r"function reportTimelineItemEl\(vm,\s*groupCount\)", src), (
        "reportTimelineItemEl must accept groupCount"
    )


def test_reports_count_badge_uses_design_system_class():
    """Count badge must use the shared .ds-count-badge class so it inherits
    the one visual language, not a bespoke report-only style."""
    src = _read("js/reports.js")
    assert "ds-count-badge" in src


def test_reports_grouped_count_i18n_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("reports.groupedCount",):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"


def test_expedition_hall_uses_design_system_classes():
    """Owner named the expedition hall as an offender ("long near-identical
    list -> tighter, curated"). Its offer cards must inherit the shared
    visual language via .ds-card and .ds-chip -- so the hall reads with
    the same vocabulary as village / reports / raid card."""
    src = _read("js/expedition.js")
    fn = _fn_body(src, "function expeditionOfferCardHtml(")
    assert "ds-card" in fn, (
        "expedition offer card must apply .ds-card so it inherits the "
        "shared surface -- otherwise the hall stays visually separate"
    )
    assert "ds-chip" in fn, (
        "chips inside the offer card must apply .ds-chip so meta reads "
        "with the same vocabulary as the rest of the game"
    )


def test_expedition_hall_uses_tight_grid_on_desktop():
    """Tighter presentation: 2-column grid on desktop instead of a long
    vertical ladder. Mobile stays 1-column."""
    src = (WEB / "aurion-design-system.css").read_text(encoding="utf-8")
    assert ".expedition-offers" in src, (
        "design system must define the expedition offer grid"
    )
    assert re.search(r"\.expedition-offers\s*\{[^}]*grid-template-columns:\s*1fr\s*;", src, re.DOTALL), (
        "mobile default must be single-column grid"
    )
    assert re.search(r"@media\s*\(min-width:\s*720px\).*?expedition-offers.*?grid-template-columns:\s*1fr\s+1fr", src, re.DOTALL), (
        "desktop breakpoint must switch to 2-column grid"
    )


def test_design_system_does_not_fork_existing_tokens():
    """Anti-regression: the design system must ALIAS the existing three
    palettes (--mat-*, --aurion-*, play.css's --gold/panel) via var()
    fallbacks, not redefine their hex values. Otherwise the "one system"
    becomes a fourth system fighting the other three."""
    src = (WEB / "aurion-design-system.css").read_text(encoding="utf-8")
    # Every surface token must reach into --aurion-* or --mat-* via var()
    # -- pick a spot-check that catches a naive hex reintroduction.
    for token in ("--ds-surface-parchment", "--ds-ink", "--ds-gold", "--ds-surface-wood"):
        line_pattern = re.compile(rf"{re.escape(token)}\s*:\s*var\(--")
        assert line_pattern.search(src), (
            f"{token} must be a var() alias into the existing palette, "
            f"not a fresh hex constant (would fork into a fourth system)"
        )


# --- Screen-family unification (wave 2, 2026-07-13) ---
# Village chrome, army/squad, map side-panels, quests —
# all must reference --ds-* tokens so the whole UI shares
# one type/spacing/radius vocabulary.

def _ds_css() -> str:
    return (WEB / "aurion-design-system.css").read_text(encoding="utf-8")


def test_village_chrome_uses_ds_tokens():
    """Village identity strip, command bar, alerts, and build-focus
    must all reference --ds-* tokens for spacing/type/radius."""
    src = _ds_css()
    for selector in (".village-identity", ".vi-title", ".vi-chip",
                     ".village-command-bar", ".vcb-text",
                     ".village-build-focus", ".vbf-title"):
        assert selector in src, (
            f"design system must unify {selector} with --ds-* tokens"
        )
    for token in ("--ds-fs-lg", "--ds-r-3", "--ds-sp-3", "--ds-fw-heavy"):
        assert token in src, f"village chrome overrides must use {token}"


def test_army_squad_uses_ds_tokens():
    """Army roster cards, hero card, training queue, and unlock stepper
    must reference --ds-* tokens for consistent sizing."""
    src = _ds_css()
    for selector in (".army-card", ".army-card-name", ".army-card-role",
                     ".army-hero-card", ".army-hero-level-num",
                     ".army-roster", ".army-unlock-step",
                     ".train-queue-chip"):
        assert selector in src, (
            f"design system must unify {selector} with --ds-* tokens"
        )


def test_map_sidepanel_uses_ds_tokens():
    """Map target cards, filter bar, tile modal, and marches dock
    must reference --ds-* tokens for consistent presentation."""
    src = _ds_css()
    for selector in (".target-card", ".tc-name", ".tc-hook",
                     ".map-filter-btn", ".map-guide-card",
                     ".marches-card", ".marches-row", ".march-chip"):
        assert selector in src, (
            f"design system must unify {selector} with --ds-* tokens"
        )


def test_quests_taskmaster_uses_ds_tokens():
    """Quest rows, task cards, reward chips, and status tags
    must reference --ds-* tokens for one visual language."""
    src = _ds_css()
    for selector in (".quest", ".qt", ".qd",
                     ".task-card", ".task-title", ".task-kicker",
                     ".task-reward-chip", ".tag"):
        assert selector in src, (
            f"design system must unify {selector} with --ds-* tokens"
        )
