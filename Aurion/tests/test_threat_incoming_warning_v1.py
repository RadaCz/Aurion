"""Incoming-attack warning (threat slice 1).

A hostile incoming (NPC retaliation, already in status.travels as hostile+inbound)
must read as a clear warning — "⚠ Attack arrives in T · from (x,y)" in Active
Orders and a banner on the map — NOT be mislabelled as friendly "Returning".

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


def test_shared_hostile_detector():
    src = _read("js/travel.js")
    assert "function isHostileTravel" in src
    body = _fn_body(src, "function isHostileTravel")
    assert "hostile" in body and "retaliation" in body.lower()


def test_active_orders_shows_threat_row_and_excludes_hostile_from_marches():
    src = _read("js/active_orders.js")
    assert "activeOrdersThreatRows" in src
    render = _fn_body(src, "function renderActiveOrders")
    assert "activeOrdersThreatRows" in render
    # threat rows carry the warning marker + testid
    threat = _fn_body(src, "function activeOrdersThreatRows")
    assert "isHostileTravel" in threat
    assert "active-orders-threat" in threat  # testid marker on the threat row
    assert "threat.incomingAttack" in threat
    # hostile items are filtered OUT of the normal march rows (no "Returning" mislabel)
    march = _fn_body(src, "function activeOrdersMarchRows")
    assert "isHostileTravel" in march


def test_map_threat_banner():
    src = _read("js/world.js")
    assert "function renderMapThreatBanner" in src
    assert "renderMapThreatBanner()" in src, "banner must be injected into renderMap"
    body = _fn_body(src, "function renderMapThreatBanner")
    assert "isHostileTravel" in body
    assert "map-threat-banner" in body  # dataset.testid on the banner element
    assert "threat.mapBanner" in body


def test_threat_i18n_parity():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("threat.incomingAttack", "threat.arrivesFrom", "threat.mapBanner"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
