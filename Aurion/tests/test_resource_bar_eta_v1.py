"""v713 slice 4 — live resource bar: fill/empty ETA + jump-to-building.

The resource card shows value/cap and production, but not the one number a
Travian player actually plans around: WHEN the warehouse overflows (or the
food runs out). Contract:
  - time-to-full = ceil((cap-val)/rate) rendered only when rate > 0 and a
    real cap exists — computed, never invented;
  - food uses the NET rate (production - troop upkeep) via the new
    status.troop_upkeep read-time projection, which mirrors the tick's
    P35.1 sink exactly (enabled flag + militia*1 + archer*2 + scout*1);
  - when net food rate < 0, the card warns with time-to-empty;
  - clicking a resource card jumps to its production building
    (villageFocusBuilding), not just the generic fields view.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _render_top() -> str:
    return _read("js/coach.js").split("function renderTop")[1]


def test_status_projects_troop_upkeep_mirroring_tick_sink():
    from game.mvp.status_cli import _troop_upkeep_projection

    # disabled world (legacy default): no drain regardless of troops
    off = _troop_upkeep_projection({"militia": 5, "archer": 3, "scout": 2}, {})
    assert off == {"enabled": False, "food_per_tick": 0}
    # enabled world: KROK 46 rates, militia*1 + archer*2 + scout*1
    on = _troop_upkeep_projection(
        {"militia": 5, "archer": 3, "scout": 2}, {"unit_upkeep_enabled": 1})
    assert on == {"enabled": True, "food_per_tick": 5 * 1 + 3 * 2 + 2 * 1}


def test_status_includes_troop_upkeep_key():
    src = (ROOT / "game" / "mvp" / "status_cli.py").read_text(encoding="utf-8")
    assert '"troop_upkeep": _troop_upkeep_projection(' in src


def test_resource_card_shows_fill_eta():
    top = _render_top()
    assert "res-eta" in top, "the card must show time-to-full"
    # v.Depth Wave 1 (2026-07-12): each resource picks its own cap (rcap) --
    # food reads the Granary-aware food_cap, others the shared warehouse cap.
    assert re.search(r"Math\.ceil\(\s*\(rcap\s*-\s*val\)", top), \
        "ETA must be computed from the resource's own cap and rate, never invented"


def test_food_uses_net_rate_and_warns_on_deficit():
    top = _render_top()
    assert "troop_upkeep" in top, "food rate must subtract the projected upkeep"
    assert "res-eta-empty" in top, "a food deficit must warn with time-to-empty"


def test_card_click_jumps_to_production_building():
    top = _render_top()
    assert "villageFocusBuilding" in top
    for bid in ("lumberyard", "clay_pit", "iron_mine", "crop_field"):
        assert bid in top, f"resource->building map must cover {bid}"


def test_eta_i18n_keys_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("res.fullEta", "res.emptyEta"):
        assert f'"{key}"' in en and f'"{key}"' in cs
