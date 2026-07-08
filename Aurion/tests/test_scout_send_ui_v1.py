"""Scout send UI (slice 3).

The scout action shows "Send N scouts (1-5) · risk X% · arrives in T"; with no
scouts home it offers "Train scouts in the Barracks →"; in-flight scouts show a
countdown in Active Orders. Reads existing status (troops.scout, target risk
band); the send count is forwarded to the backend which already consumes/risks it.

Static source + i18n contract (aurion_web/ + the quick route count plumbing).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str, base: Path = WEB) -> str:
    return (base / rel).read_text(encoding="utf-8")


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


def test_scout_action_shows_send_n_risk_eta():
    src = _read("js/world.js")
    assert "function scoutActionHtml" in src
    body = _fn_body(src, "function scoutActionHtml")
    assert 'data-testid="scout-send"' in body
    assert 'data-testid="scout-count"' in body           # the N picker value
    assert "scout.sendN" in body and "scout.meta" in body  # "Send N", "risk X% · arrives T"
    # risk and eta are computed, not faked
    assert "scoutRiskPct" in src and "scoutEtaTicks" in src


def test_no_scouts_offers_train_cta():
    src = _read("js/world.js")
    body = _fn_body(src, "function scoutActionHtml")
    assert 'data-testid="scout-no-scouts"' in body
    assert 'data-testid="scout-train-cta"' in body
    assert "scout.noScouts" in body and "scout.trainCta" in body
    assert "function goTrainScouts" in src


def test_doScout_forwards_count():
    src = _read("js/world.js")
    body = _fn_body(src, "async function doScout")
    assert "count" in body, "doScout must forward the chosen scout count"


def test_quick_route_forwards_count():
    route = _read("clients/game_api/quick_actions_route.py", ROOT)
    i = route.index('quick/scout')
    seg = route[i:i + 600]
    assert '"count"' in seg, "quick/scout payload must include count (send-N)"


def test_active_orders_scout_countdown():
    src = _read("js/active_orders.js")
    assert "activeOrdersScoutRows" in src
    assert "activeOrdersScoutRows" in _fn_body(src, "function renderActiveOrders")


def test_scout_ui_i18n_parity():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("scout.sendN", "scout.meta", "scout.noScouts", "scout.trainCta", "orders.scouting"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
