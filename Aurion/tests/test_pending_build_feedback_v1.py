"""Clicking Build must be visibly acknowledged — no "Nothing running" lie.

Found live (fresh guest, port 8099): /api/game/quick/build queues a command
that only materializes in status.queues.build on the NEXT tick. The client's
only refresh after the POST is a one-shot setTimeout(...,900) in app.js's
doFlowAction (village.js's doBuild scheduled no refresh at all), and the
background poll runs every 6s (shell.js). So for up to ~7 seconds after the
player's first meaningful action, three surfaces actively denied it:

  - Active Orders said "Nothing running. Start one:" (empty-state fallback)
  - the village alert strip said "Builders idle - queue a build" (va-build)
  - renderVillageBuildFocus rendered nothing (returns null on empty queue)

At fast dev tick speeds the build even completes before any poll, so the
player NEVER sees an in-progress state at all - click, silence, and the
building is suddenly done.

Fix reuses the established client-side pending pattern (pending scouts in
world.js / activeOrdersScoutRows): js/pending_orders.js keeps a tick-scoped
in-memory registry; POST sites register on success; the three surfaces
above consult it as a fallback until a status from a later tick supersedes
it (the command executes on the very next tick, so any status with
tick > reg_tick carries the real truth - queue row, or completed building,
or a rejection; the pending entry drops in all three cases).

Static-source contract tests (same convention as
test_village_rally_strip_null_guard_v1.py / test_kingdom_social_rival_format_v1.py).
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


def test_pending_orders_module_exists_and_is_loaded_by_play_html():
    assert (WEB / "js" / "pending_orders.js").exists(), (
        "js/pending_orders.js missing - the client-side pending-order "
        "registry that bridges the click->tick->poll gap"
    )
    play = _read("play.html")
    assert "js/pending_orders.js" in play, "play.html must load js/pending_orders.js"
    # must load before its consumers
    assert play.index("js/pending_orders.js") < play.index("js/active_orders.js")
    assert play.index("js/pending_orders.js") < play.index("js/village.js")


def test_pending_registry_is_tick_scoped_not_wallclock_only():
    src = _read("js/pending_orders.js")
    body = _fn_body(src, "function pendingOrders(")
    assert "reg_tick" in body, (
        "pendingOrders must drop entries once a status from a LATER tick "
        "arrives (the command executes on the very next tick, so that "
        "status carries the real truth) - not rely on wall-clock expiry alone"
    )


def test_flow_action_registers_pending_build_or_train():
    src = _read("js/app.js")
    body = _fn_body(src, "async function doFlowAction(")
    assert "registerPendingOrder" in body, (
        "doFlowAction's /quick/(build|train) branch must register a pending "
        "order on POST success so panels acknowledge the action immediately"
    )


def test_village_do_build_registers_pending_and_refreshes():
    src = _read("js/village.js")
    body = _fn_body(src, "async function doBuild(")
    assert "registerPendingOrder" in body, (
        "doBuild must register a pending build on success - it previously "
        "gave no panel feedback at all until the 6s background poll"
    )
    assert "refresh(" in body, (
        "doBuild must schedule a refresh after queuing (parity with "
        "doFlowAction) so the real queue row replaces the pending one promptly"
    )


def test_builders_idle_alert_suppressed_while_a_build_is_pending():
    src = _read("js/village.js")
    body = _fn_body(src, "function renderVillagePriorityAlerts(")
    assert "pendingOrders" in body, (
        'regression: the "Builders idle - queue a build" chip must not '
        "render while a just-queued build is pending - that is the exact "
        "lying-screen state found live"
    )


def test_build_focus_panel_shows_pending_build_as_fallback():
    src = _read("js/village.js")
    body = _fn_body(src, "function renderVillageBuildFocus(")
    assert "pendingOrders" in body, (
        "renderVillageBuildFocus must render the pending build when "
        "queues.build is still empty - the village scene owns the build "
        "queue (v713 slice 6), so it must acknowledge the click"
    )


def test_active_orders_build_row_shows_pending_build_as_fallback():
    src = _read("js/active_orders.js")
    body = _fn_body(src, "function activeOrdersBuildRow(")
    assert "pendingOrders" in body, (
        'regression: Active Orders must not fall through to "Nothing '
        'running. Start one:" while a just-queued build is pending'
    )


def test_pending_i18n_keys_exist_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("orders.pending",):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
