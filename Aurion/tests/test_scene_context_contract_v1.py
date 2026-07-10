"""Scene context contract (clarity pass Slice 1 — the thin, honest version).

The audit's context-panel contract is largely carried by surfaces that already
exist: the taskmaster dock (title + ONE primary CTA + claim link), the Active
Orders dock (what's running), the map tile sheet (selected-target context),
the army summary and the result-first report card. Building ANOTHER panel
would contradict the same audit's "fewer panels, one CTA" direction — so this
locks the contract onto the existing surfaces instead:

  1. Village/Map/Army/Reports each render their scene context.
  2. The persistent rail renders EXACTLY ONE task card (the context panel).
  3. Map context = selected tile detail, or the recommended-target guide when
     nothing is selected (never a naked grid).
  4. No surface invents values — missing data renders hints, not numbers.

The live counterpart is test_first_15min_browser_loop_v1 (clicks through all
four scenes in Chromium). Static contracts here.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_persistent_rail_hosts_one_task_card():
    # The context panel is the taskmaster card: rendered once per refresh into
    # the persistent #taskmasterDock (outside #view, so it survives scene swaps).
    html = _read("play.html")
    assert html.count('id="taskmasterDock"') == 1
    assert html.count('id="activeOrdersDock"') == 1
    task = _read("js/taskmaster_dock.js")
    fn = task.split("function renderTaskmasterDock")[1]
    assert fn.count('data-testid="taskmaster-card"') >= 1
    assert "dock.innerHTML=" in fn, "render replaces the dock content — one card per render"


def test_village_scene_renders_stage_and_recommended_action():
    village = _read("js/village.js")
    assert "village-stage" in village or "travian-stage" in village
    # exactly one recommended build target highlighted (the quest target slot)
    assert "slot-quest-target" in village


def test_map_scene_context_selected_or_guide():
    world = _read("js/world.js")
    # selected tile -> detail sheet with coords + distance
    assert "mapTileModalHtml" in world and 'data-testid="tile-distance"' in world
    # nothing selected -> the recommended-target guide keeps the map decisive
    assert 'data-testid="map-recommended-jump"' in world or "mapPrimaryGuide" in world


def test_army_scene_renders_accounting_summary():
    army = _read("js/army.js")
    assert 'data-testid="army-total-count"' in army
    assert "armyAwayCounts" in army, "away troops are real accounting, not a guess"
    assert "train-queue-strip" in army, "training in flight is part of the army context"


def test_reports_scene_leads_with_result_card():
    reports = _read("js/reports.js")
    assert 'dataset.testid="reports-result"' in reports
    # result-first: verdict/coords in the head, technical proof only in debug
    assert "debugMode()" in reports.split("function reportProofHtml")[1][:300]


def test_no_invented_values_in_context_surfaces():
    # Missing backend data must degrade to hints/disabled reasons, not numbers.
    world = _read("js/world.js")
    assert "travel_ticks" in world or "marchTicks" in world
    # march ticks render only when the backend sent them (non-null guard)
    assert "marchTicks!=null" in world.replace(" ", ""), \
        "ETA renders only from backend truth (no invented march time)"