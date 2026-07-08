"""Replay formations reflect the chosen tactic (FÁZE A, UI-only).

Over the existing aggregate frames, the figurines arrange and advance by the
resolved tactic: AGGRESSIVE_PUSH presses forward, FORTIFY_DELAY holds a line,
SKIRMISH_KITE splits into mobile wings. Pure presentation — no combat core.

Static source + i18n contract (aurion_web/).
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


def test_tactic_maps_to_distinct_formations():
    src = _read("js/combat.js")
    assert "function replayTacticStance" in src
    body = _fn_body(src, "function replayTacticStance")
    # the three resolved tactics map to three distinct formation classes
    assert "AGGRESS" in body and "formation-aggressive" in body
    assert "FORTIFY" in body and "formation-defensive" in body
    assert "SKIRMISH" in body and "formation-mobile" in body


def test_board_tags_each_army_with_its_formation():
    src = _read("js/combat.js")
    board = _fn_body(src, "function renderReplayBoard")
    # each army carries a data-formation derived from the summary's tactic
    assert "attacker_tactic_used" in board and "defender_tactic_used" in board
    assert 'data-formation=' in board
    assert 'data-testid="replay-formation-atk"' in board
    assert 'data-testid="replay-formation-def"' in board


def test_formation_drives_advance_in_apply_frame():
    src = _read("js/combat.js")
    assert "function replayFormationAdvance" in src, "advance factor must be formation-driven"
    apply = _fn_body(src, "function applyReplayFrame")
    # the approach shift is scaled per army's formation, not a single fixed shift
    assert "replayFormationAdvance" in apply
    assert "dataset.formation" in apply or "data-formation" in apply


def test_formation_css_is_distinct_per_stance():
    css = _read("aurion-shell.css")
    for cls in (".formation-aggressive", ".formation-defensive", ".formation-mobile"):
        assert cls in css, f"missing formation CSS {cls}"


def test_formation_i18n_parity():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("combat.formationAggressive", "combat.formationDefensive",
                "combat.formationMobile", "combat.formationBalanced"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
