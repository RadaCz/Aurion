"""Village Depth Wave 1, Task 5 UI half (owner-approved 2026-07-12):
"Market/trade UI: bez budovy -> 'Build Marketplace first' + CTA; s budovou
-> odemčeno."

Browsing (the offer list) stays visible either way -- matches the backend
gate design (list_offers is deliberately ungated, only create/accept are).
The trade ACTIONS (create-suggested, accept-npc) are replaced by a single
locked CTA when the player has no Marketplace, instead of exposing buttons
that would just error against the new backend gate.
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


def test_market_body_checks_marketplace_level():
    src = _read("js/market.js")
    body = _fn_body(src, "async function renderMarketBodyHtml(")
    assert "buildings" in body and "market" in body, (
        "renderMarketBodyHtml must read the village's own market building "
        "level to decide whether to show the locked CTA"
    )


def test_market_locked_cta_uses_village_focus():
    src = _read("js/market.js")
    body = _fn_body(src, "async function renderMarketBodyHtml(")
    assert "villageFocusBuilding" in body, (
        "the locked-state CTA must reuse the existing villageFocusBuilding "
        "helper (same pattern as other locked-building CTAs), not invent "
        "new navigation"
    )
    assert "market-locked" in body, "missing a testid for the locked state"


def test_market_ui_gate_i18n_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("market.buildFirst", "market.buildFirstHint"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
