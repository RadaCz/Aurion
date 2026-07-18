"""CONTRACT art.1/2 D — the village headline shows the commander's NAME, never a raw id.

Playtest of articles 1-5 (2026-07-18), findings F1+F2 (both blocks-loop):
  F1: `SPAN.vi-title` rendered `"guest_00010 · Humans — Generalists"` — the raw
      internal player id as the village's primary title, on desktop/HD/mobile.
  F2: the commander name the player types in entry step 1 IS persisted
      (`localStorage['aurion.play.session.v1'].display_name`) but a full text-node
      walk found ZERO visible occurrences — the slot it belongs in is occupied by F1.

Cause: village.js built the title from `S.sess.nickname || S.sess.player_id`, but the
entry flow stores the chosen name as `display_name` (not `nickname`), so it always
fell through to the raw id. shell.js already had the correct pattern for the "me"
pill (R15 BLOK E: "no raw player_id in the me pill") — the village title was simply
missed by that sweep.

Pins: the title prefers display_name/desired_name/nickname, and NEVER falls back to
player_id (a neutral i18n label is used instead).
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _village_js() -> str:
    return (REPO / "aurion_web" / "js" / "village.js").read_text(encoding="utf-8")


def _title_nick_expr() -> str:
    """The expression feeding the vi-title span."""
    src = _village_js()
    m = re.search(r"const\s+nick\s*=\s*(.+?);", src)
    assert m, "village.js no longer defines `nick` for the village title — re-derive this test"
    return m.group(1)


def test_village_title_never_falls_back_to_player_id_v1() -> None:
    expr = _title_nick_expr()
    assert "player_id" not in expr, (
        f"CONTRACT art.1/2 D FAIL: the village title falls back to the raw internal player id "
        f"(renders 'guest_000NN' as the village headline). Use the commander's display name and "
        f"a neutral label instead. nick={expr!r}"
    )


def test_village_title_uses_the_name_the_player_chose_v1() -> None:
    expr = _title_nick_expr()
    assert "display_name" in expr, (
        f"CONTRACT art.1 D FAIL: the entry flow persists the chosen commander name as "
        f"`display_name`; the village title must render it (today it is stored but never shown). "
        f"nick={expr!r}"
    )


def test_village_title_has_neutral_fallback_label_v1() -> None:
    """With no name at all the title must still read as a person, not be empty."""
    expr = _title_nick_expr()
    assert "common.anonymous" in expr, (
        f"village title needs the neutral i18n fallback (common.anonymous) when no name is "
        f"known — same contract as the me-pill in shell.js. nick={expr!r}"
    )
