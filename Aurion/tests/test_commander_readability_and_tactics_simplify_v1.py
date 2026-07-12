"""P3 identity (owner directive 2026-07-12, presentation only, no combat math
change): commander readable + tactics simplified to 2 shown by default.

Finding 1 — commander card was chip soup: Level/HP/ATK/spell all rendered as
same-weight chips in one row, competing for attention, no visual hierarchy.
The army screen ALREADY establishes a "big number + label, then breakdown
chips" pattern immediately above (the roster's army-total block,
army-total-num=32px/800 gold) — the commander card now follows the same
grammar instead of inventing new visual language.

Finding 2 — the raid tactic picker rendered every attack-tagged tactic (6
today) as equal cards unconditionally, no progressive disclosure, no
research gating (there is none — CLAUDE.md's own scope note: don't invent
one here). "2 shown, no combat math change" means the DEFAULT-VISIBLE set
shrinks to 2; every tactic stays equally selectable/functional once
expanded — attackerTacticsFromPresets (the actual selectable set) is
untouched.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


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


def test_commander_card_has_a_headline_level_number():
    body = _fn_body(_read("js/army.js"), "function renderArmy(")
    assert "army-hero-level-num" in body, (
        "the commander's level must render as a large headline number "
        "(army-hero-level-num), the same visual weight the roster's own "
        "army-total-num block already establishes on this screen"
    )


def test_tactic_picker_shows_only_two_by_default():
    src = _read("js/combat.js")
    body = _fn_body(src, "function renderTacticPickerOptions(")
    assert "tactic-show-more" in body, (
        "the tactic picker must expose a 'show more' toggle instead of "
        "rendering all attack tactics as equal cards unconditionally"
    )


def test_tactic_selectability_is_unchanged_by_the_display_limit():
    """The underlying selectable set (attackerTacticsFromPresets) must NOT
    be touched — only how many render by default. No combat math change."""
    src = _read("js/combat.js")
    fn_start = src.index("function attackerTacticsFromPresets")
    fn_body = _fn_body(src, "function attackerTacticsFromPresets(")
    assert "slice(0" not in fn_body and "slice(0," not in fn_body, (
        "attackerTacticsFromPresets must return the FULL selectable set — "
        "any display limit belongs in the render function, not here"
    )


def test_readability_and_tactics_i18n_keys_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("army.commanderLevelLabel", "combat.showMoreTactics", "combat.showFewerTactics"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
