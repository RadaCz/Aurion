"""Map filter chips carry live counts (UI audit #22).

The left map filter bar looked like a debug toggle strip — labels with no
signal. The audit asks for per-filter counts ("Enemies 3", "NPC 8",
"Dungeons 2") computed from the current visible tiles, so the bar reads as a
map legend, not a filter dump. Counts come from S.map.tiles via per-category
predicates that mirror tileMatchesMapFilter (same "mine" rule: a tile is mine
when occupied_by === my village_id). Static contracts.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_filter_count_helper_exists():
    src = _read("js/world.js")
    assert "function mapFilterCount" in src, "need a per-category count helper"
    # counts read the same tile source the map paints from
    assert "S.map" in src.split("function mapFilterCount")[1][:400]


def test_filter_bar_renders_counts():
    src = _read("js/world.js")
    bar = src.split("function renderMapFilterBar")[1]
    bar = bar[:bar.index("\nfunction ")]
    assert "mapFilterCount" in bar, "filter bar must show the per-category count"
    assert 'data-testid="map-filter-count-' in bar, "each count needs a stable testid"


def test_count_mirrors_mine_rule():
    src = _read("js/world.js")
    fn = src.split("function mapFilterCount")[1]
    fn = fn[:fn.index("\nfunction ")]
    # the 'mine' predicate matches the paint loop: occupied_by === village_id
    assert "occupied_by" in fn and "village_id" in fn, "count must use the same mine rule as the paint loop"
    # every toggleable category is counted
    for cat in ("enemies", "owned", "npc", "dungeon", "oasis", "fog"):
        assert f'"{cat}"' in fn or f"'{cat}'" in fn, f"count helper missing category {cat}"


def test_count_and_filter_classify_poi_by_type_or_kind():
    """Owner playtest regression: the map PAINTS a POI's kind through poiKind /
    isDungeonTile, which read `poi.type || poi.kind`. The count and the paint
    filter read `poi.type` alone, so a POI carrying only `kind` drew a dungeon
    glyph yet counted 0 ("Dungeon 0" over 8 visible), and every POI (dungeons,
    oases) counted as "NPC". Both the count and the filter must classify through
    the same shared predicates the glyph uses, so the number matches the map."""
    src = _read("js/world.js")

    def _fn(name: str) -> str:
        body = src.split(f"function {name}")[1]
        return body[: body.index("\nfunction ")]

    for name in ("mapFilterCount", "tileMatchesMapFilter"):
        fn = _fn(name)
        # dungeon classified via the type||kind predicate, not poi.type alone
        assert "isDungeonTile" in fn, f"{name} must classify dungeon via isDungeonTile (type||kind)"
        # npc = npc camps, via the shared poiKind classifier — not every poi
        assert "poiKind" in fn, f"{name} must classify npc via poiKind (type||kind), not any poi"
