"""P4 "Builders idle" flicker (owner directive 2026-07-12, previously
self-flagged): live-traced root cause.

A build that completes within 1-2 ticks (common at fast tick speeds)
NEVER populates status.queues.build -- it starts and finishes between
poll cycles. The pending-order optimistic entry (pending_orders.js)
correctly expires ~2 ticks after registration (its own documented grace
window), but renderVillagePriorityAlerts' idle-alert condition
(!buildQ.length && !pendingB.length) only ever looks at "is anything
queued/pending right now" -- it never considers "did a build just
finish", so for one render window right after a fast build completes,
BOTH signals read empty and the honest-just-a-moment-ago screen flashes
"Builders idle" immediately after a successful build.

Fix: reuse the EXISTING player_feed (no new state) -- if the most recent
feed item is BUILD_FINISHED within a small recency window of the current
tick, treat that as "not idle" too, same as an active queue row would.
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


def test_idle_alert_checks_recent_build_finished_feed():
    src = _read("js/village.js")
    body = _fn_body(src, "function renderVillagePriorityAlerts(")
    assert "BUILD_FINISHED" in body, (
        "the idle-alert condition must also recognize a just-finished "
        "build (via player_feed, no new state) -- otherwise a fast build "
        "that never populates queues.build flashes 'Builders idle' right "
        "after it succeeds"
    )
