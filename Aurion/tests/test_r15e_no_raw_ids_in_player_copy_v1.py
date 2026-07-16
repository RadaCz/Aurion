"""Round-15 BLOK E — no raw internal IDs in player-facing copy.

Owner playtest 16.7.: "hráč vidí raw ID m_000001 (na marketu)" —
porušení pravidla: `[a-z]_[0-9]+` patterns are internal offer/NPC
identifiers, not player copy. Owner: "sweep všech ploch na
[a-z]_[0-9]+ vzory v player copy, každý únik = slice."

## What R15-E fixed

market.js:renderMarketBodyHtml — offer card headline was
`<b>${oid.slice(0,12)}</b>` = "m_000001" leaking as the title.
Replaced with the trade summary string ("🪵 30 → 🧱 50"); the ID
moved to a data-offer-id attribute for owner-side debug.

## What this test locks in

Static source scan of `aurion_web/js/*.js`:

  * No `.textContent = <expr>.id` or `.slice(0,N)` patterns on
    raw offer_id / market_id / npc_id being written to a player-
    visible element (via <b>, span.title, .name-plate, etc).

  * A limited-scope grep for the specific market-offer regression:
    `<b>${...oid.slice` inside market.js must be absent (that was
    the exact leak).

This test errs toward false-positive-clean: it doesn't attempt to
parse JS. It only checks known-shape offenders on files with a
history of ID leaks (market.js, quests.js, world.js, reports.js).
When a new leak lands, add its shape here as a specific check.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
JS_DIR = ROOT / "aurion_web" / "js"


def test_r15e_market_offer_no_raw_id_headline_v1() -> None:
    """The specific market.js:renderMarketBodyHtml offer card leak that
    owner reported. Never let `<b>${oid.slice(0,N)}` land in player copy again."""
    src = (JS_DIR / "market.js").read_text(encoding="utf-8")
    # The old bug pattern (what MUST NOT exist)
    forbidden = re.search(r"<b>\$\{escHtml\(oid\.slice", src)
    assert forbidden is None, (
        "R15-E FAIL: market.js still renders raw offer_id (oid.slice) inside <b> — "
        "that's the exact 'm_000001' leak from owner playtest. Use the trade summary "
        "as the headline; keep the id on data-offer-id."
    )
    # And the new pattern (what MUST exist for the fix to be shipped)
    fix_marker = "data-offer-id=" in src and "tradeSummary" in src
    assert fix_marker, (
        "R15-E FAIL: market.js is missing the trade-summary headline + data-offer-id "
        "debug attribute. The R15-E fix hasn't landed or was reverted."
    )


def test_r15e_no_visible_bare_id_patterns_in_shipped_js_v1() -> None:
    """Sweep the shipped JS for shapes that historically leaked raw IDs
    into player copy. This is a low-noise heuristic — it catches the
    known offender shapes without trying to parse JS."""
    offenders: list[str] = []
    # Shape 1: `<b>${...id.slice(...)}</b>` — used to be market.js leak
    shape1 = re.compile(r"<b>\$\{[^}]*\b(?:id|offer_id|player_id|market_id|npc_id)\b[^}]*\.slice\(")
    # Shape 2: `textContent = <expr>.id`  (rare but seen in old files)
    shape2 = re.compile(r"\.textContent\s*=\s*[^;]+\.(?:offer_id|player_id|market_id|npc_id)\b")
    for js in sorted(JS_DIR.glob("*.js")):
        text = js.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if shape1.search(line):
                offenders.append(f"{js.name}:{lineno} — <b>${{id.slice(...)}} pattern: {line.strip()[:120]}")
            if shape2.search(line):
                offenders.append(f"{js.name}:{lineno} — textContent = ...id pattern: {line.strip()[:120]}")
    assert not offenders, (
        "R15-E FAIL: raw-ID leak shapes found in shipped JS. Each is a violation of "
        "owner's rule 'no raw IDs in player copy'. Move the ID to a data-* attribute "
        "and use human-readable copy as the visible text.\n  " + "\n  ".join(offenders)
    )
