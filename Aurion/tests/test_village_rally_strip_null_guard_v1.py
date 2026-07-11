"""Regression lock: renderRallyPointStrip() crashed the ENTIRE village tab.

js/villagers.js:100 read `if(!travels.length&&!exp.length) return null;` — but
`exp` is `travelingExpedition()`, which returns a single object or `null`
(see js/expedition.js:105-107: `.find(...)||null`), never an array. Whenever
a player had zero active travels and no traveling expedition — the default,
most common state — `exp` was `null` and `null.length` threw a TypeError
inside renderVillage() (village.js:1236), which propagated out of
switchTab() (app.js), breaking the canonical village screen render entirely.

Found live: booting the real preview stack (port 8099), calling
switchTab("village") after clearing travel state raised
"Cannot read properties of null (reading 'length')" at
renderRallyPointStrip (villagers.js:100). Fixed by checking `!exp` instead
of `!exp.length`. Live-verified the fix on the same stack afterward:
switchTab("village") with travels=[] and exp=null now completes cleanly.

Static source contract only (no JS execution harness in this repo).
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


def test_rally_point_strip_function_exists():
    src = _read("js/villagers.js")
    assert "function renderRallyPointStrip()" in src


def test_rally_point_strip_does_not_call_length_on_expedition_result():
    src = _read("js/villagers.js")
    body = _fn_body(src, "function renderRallyPointStrip()")
    # exp is travelingExpedition() -> a single object or null, never an
    # array. `.length` on it crashes whenever no expedition is traveling.
    assert "exp.length" not in body, (
        "regression: renderRallyPointStrip guards on exp.length again — "
        "travelingExpedition() returns an object or null, not an array; "
        "null.length throws and crashes the whole village tab render"
    )


def test_rally_point_strip_guards_with_falsy_exp_check():
    src = _read("js/villagers.js")
    body = _fn_body(src, "function renderRallyPointStrip()")
    assert "!travels.length&&!exp)" in body.replace(" ", "")


def test_traveling_expedition_returns_object_or_null_not_array():
    # Cross-check the assumption this guard relies on: travelingExpedition()
    # is a single-item find(), never an array.
    src = _read("js/expedition.js")
    body = _fn_body(src, "function travelingExpedition()")
    assert ".find(" in body
    assert "||null" in body.replace(" ", "")
