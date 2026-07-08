"""Replay renders per-unit HP (B2, UI).

When the resolver emits per-unit detail (attacker/defender_units_detail), each
figurine shows its own HP bar; without it the renderer falls back to count-based
figurines. Static source contract (aurion_web/).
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


def test_reader_pulls_per_unit_detail():
    src = _read("js/combat.js")
    assert "function replayUnitDetail" in src
    body = _fn_body(src, "function replayUnitDetail")
    assert "attacker_units_detail" in body and "defender_units_detail" in body


def test_figurines_draw_per_unit_hp():
    src = _read("js/combat.js")
    body = _fn_body(src, "function replayFigurineRowHtml")
    # per-unit branch reads hp/hp_max and renders an HP bar element
    assert "hp_max" in body and "replay-fig-hp" in body
    assert 'data-testid="replay-unit-hp"' in body
    # graceful fallback path is still present (old replays without detail)
    assert "replay-fig-fallen" in body


def test_side_groups_pass_detail_through():
    src = _read("js/combat.js")
    body = _fn_body(src, "function replaySideGroupsHtml")
    assert "replayUnitDetail(view,side,idx" in body.replace(" ", "")


def test_per_unit_hp_css_present():
    css = _read("aurion-shell.css")
    assert ".replay-fig-hp" in css and ".replay-fig-hp-fill" in css
