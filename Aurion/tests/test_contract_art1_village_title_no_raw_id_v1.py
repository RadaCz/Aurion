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
player_id (a neutral i18n label is used instead). It also rejects a raw `guest_` id
even when `beta/start` echoes it into `display_name` (entry skipped) — the exact
R15 BLOK E guard the me-pill uses in api.js:startFreshSession.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _village_js() -> str:
    return (REPO / "aurion_web" / "js" / "village.js").read_text(encoding="utf-8")


def _title_nick_block() -> str:
    """The nick assignment block feeding the vi-title span — the `const|let nick = ...`
    definition through its neutral-fallback assignment.

    `//` line comments are stripped: the block is preceded/followed by an explanatory note
    that legitimately mentions `player_id`, and a comment must never mask (or fake) a real
    regression in the executable expression.
    """
    src = _village_js()
    m = re.search(r"(?:const|let)\s+nick\s*=.*?common\.anonymous[^;]*;", src, re.DOTALL)
    assert m, "village.js no longer defines `nick` for the village title — re-derive this test"
    block = re.sub(r"//[^\n]*", "", m.group(0))
    return block


def test_village_title_never_falls_back_to_player_id_v1() -> None:
    block = _title_nick_block()
    assert "player_id" not in block, (
        f"CONTRACT art.1/2 D FAIL: the village title falls back to the raw internal player id "
        f"(renders 'guest_000NN' as the village headline). Use the commander's display name and "
        f"a neutral label instead. nick block={block!r}"
    )


def test_village_title_uses_the_name_the_player_chose_v1() -> None:
    block = _title_nick_block()
    assert "display_name" in block, (
        f"CONTRACT art.1 D FAIL: the entry flow persists the chosen commander name as "
        f"`display_name`; the village title must render it (today it is stored but never shown). "
        f"nick block={block!r}"
    )


def test_village_title_has_neutral_fallback_label_v1() -> None:
    """With no name at all the title must still read as a person, not be empty."""
    block = _title_nick_block()
    assert "common.anonymous" in block, (
        f"village title needs the neutral i18n fallback (common.anonymous) when no name is "
        f"known — same contract as the me-pill in shell.js. nick block={block!r}"
    )


def test_village_title_rejects_raw_guest_id_v1() -> None:
    """Stronger R15 BLOK E parity: beta/start can echo the raw `guest_NNN` id into
    `display_name` when entry was skipped, so a non-empty display_name is NOT enough — the
    title must reject a `guest_`-prefixed value the same way api.js:startFreshSession does
    for the me-pill, or the raw id leaks back into the headline through the display_name slot.
    """
    block = _title_nick_block()
    assert re.search(r"guest_", block), (
        f"CONTRACT art.1/2 D FAIL: the village title accepts a raw guest id echoed into "
        f"display_name. It must guard `/^guest_/i` and fall back to the neutral label, matching "
        f"R15 BLOK E in api.js:startFreshSession. nick block={block!r}"
    )
