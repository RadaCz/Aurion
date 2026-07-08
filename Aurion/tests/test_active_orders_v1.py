"""Active Orders — one persistent panel surfacing build/train/research/marches
from existing status (queues, research_surface, travels). Read-only, no modal.

Static source + wiring contracts (aurion_web/ only).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_active_orders_module_reads_existing_status():
    src = _read("js/active_orders.js")
    assert "function renderActiveOrders" in src
    assert "window.renderActiveOrders=renderActiveOrders" in src.replace(" ", "")
    # surfaces all in-flight sources that exist in status
    assert ".queues" in src and "build" in src and "train" in src
    assert "research_surface" in src or "researchSurface(" in src
    assert "travels" in src or "marchesIncomingOutgoing(" in src
    assert 'data-testid="active-orders"' in src


def test_active_orders_is_persistent_not_a_modal():
    src = _read("js/active_orders.js")
    # renders into a persistent dock, never opens a modal
    assert "#activeOrdersDock" in src
    assert "openGameModal" not in src
    html = _read("play.html")
    assert 'id="activeOrdersDock"' in html
    assert "js/active_orders.js" in html


def test_active_orders_in_refresh_loop():
    app = _read("js/app.js")
    assert "renderActiveOrders()" in app


def test_redundant_docks_consolidated():
    # build-queue + marches docks defer to Active Orders (no duplicate surfaces)
    for rel in ("js/build_queue_dock.js", "js/marches_dock.js"):
        src = _read(rel)
        assert 'if(typeof renderActiveOrders==="function")' in src, f"{rel} must defer to Active Orders"


def test_active_orders_i18n_parity():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("orders.title", "orders.building", "orders.training", "orders.research",
                "orders.march", "orders.returning", "orders.doneAt", "orders.empty"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
