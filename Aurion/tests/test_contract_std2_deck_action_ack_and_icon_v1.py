"""CONTRACT std.2 (every click acknowledges) + D (no garbled copy) for the map deck action.

Playtest of articles 1-5 (2026-07-18):
  F4 (D-fail, art.5): clicking the map modal's primary "Scout (x,y)" produced ZERO
      visible acknowledgment — after 2.5 s the modal was byte-identical (same tile,
      same enabled button, no toast, no march marker), so the player cannot tell the
      click registered and is invited to re-dispatch.
  F9 (cosmetic, art.3/5): the same button rendered `"🔭 🔭 Scout (-1,-1)"` — a
      doubled icon, reproduced on every tile across 5 sessions.

Both live in `deckActionButtonHtml` (aurion_web/js/shell.js): it emitted a bare
`onclick='doFlowAction(...)'` (no optimistic ack, unlike build/train/expedition/
research which all use `wrapPendingAck`), and it unconditionally prefixed an icon
onto a label that already carries one (player_flow builds labels like
"🔭 Scout (3,0)" / "⚔️ Raid (3,0)").

Pins: the deck action acknowledges the click, and never doubles the icon.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _deck_action_fn() -> str:
    src = (REPO / "aurion_web" / "js" / "shell.js").read_text(encoding="utf-8")
    start = src.index("function deckActionButtonHtml(")
    nxt = src.index("\nfunction feedItemIcon", start)
    return src[start:nxt]


def test_deck_action_click_is_acknowledged_v1() -> None:
    fn = _deck_action_fn()
    assert "wrapPendingAck" in fn, (
        "CONTRACT std.2 FAIL: the map deck action (Scout/Raid primary CTA) fires doFlowAction "
        "with no optimistic acknowledgment, so the click looks ignored (playtest F4: modal "
        "byte-identical after 2.5 s). Wrap it like build/train/expedition/research do."
    )
    # A bare, unwrapped doFlowAction onclick must not survive.
    bare = re.search(r"onclick\s*=\s*['\"]?\s*doFlowAction\(", fn)
    assert not bare, (
        f"deck action still has a bare doFlowAction onclick (no ack wrapper): {bare.group(0)!r}"
    )


def test_deck_action_does_not_double_the_icon_v1() -> None:
    fn = _deck_action_fn()
    # The icon must not be blindly concatenated in front of the label; there has to be
    # a guard that checks whether the label already starts with it.
    blind = re.search(r"\$\{ic\}\s+\$\{escHtml\(act\.label", fn)
    assert not blind, (
        "CONTRACT D FAIL: the deck action prepends an icon onto a label that already carries "
        "one, rendering '🔭 🔭 Scout (x,y)' (playtest F9). Only add the icon when the label "
        "does not already start with it."
    )
