"""P4 overlapping panels re-verify (owner directive 2026-07-12): the
post-combat toast ("Battle resolved — View report / Claim reward") and
the replay modal.

Live-verified first (not assumed): computed styles on a real toast
showed pointer-events:none inherited by its own action buttons
(post-replay-claim-cta) -- .toast.show never resets pointer-events, so
the toast's own CTAs render but cannot be clicked for their whole
4.8-6.2s lifetime. Separately, z-index stacking (modal 100 > toast 60)
IS correct -- the reported "overlap" is the toast remaining visible
behind/around the replay modal for that same window, not a z-order bug.

Two scoped fixes:
1. Toast buttons get pointer-events:auto (the toast background itself
   stays click-through for the common plain-text-toast case).
2. openReplayViewer dismisses any lingering post-combat toast the
   instant the modal opens, so a stale toast never lingers behind it.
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


def test_toast_buttons_are_clickable():
    css = _read("play.css")
    assert ".toast button{pointer-events:auto}" in css, (
        "the toast's own action buttons (Claim reward / View report) must "
        "override the toast's pointer-events:none, or they render but "
        "cannot be clicked for the toast's entire lifetime"
    )


def test_replay_viewer_dismisses_lingering_toast():
    src = _read("js/combat.js")
    body = _fn_body(src, "async function openReplayViewer(")
    assert "toast" in body.lower(), (
        "openReplayViewer must dismiss any lingering post-combat toast "
        "when it opens, so a stale toast never remains visible behind "
        "the replay modal"
    )
