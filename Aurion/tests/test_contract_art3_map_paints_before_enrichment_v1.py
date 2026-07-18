"""CONTRACT art.3 / TCF "the map is never a blank spinner" — paint tiles as soon
as the map data lands, don't block the first paint on an enrichment call.

Playtest of articles 1-5 (2026-07-18), finding F3 (blocks-loop): after F5 the map
was a dark skeleton ("Loading map…" over an empty grid) for many seconds.

Measured in the real browser (resource timing, one reload):
    /api/game/map        start 2404ms  dur  115ms   <- tiles are ready here
    /api/game/ui/world   start 2521ms  dur 2208ms   <- but the paint waited for this

`renderMap` awaited `fetchUiWorldWithTimeout(...)` BEFORE its first
`paintMapFromData(d, ...)`, so the skeleton stayed up for the whole ui/world
round-trip even though the tile data had already arrived. ui/world is an
enrichment overlay, not a prerequisite: `renderMap` already paints with a
possibly-null uiWorld on the cached path (`paintMapFromData(S.map, S.uiWorld||null,
{refreshing:true})`), so painting first and enriching after is a supported shape.

Pin: inside renderMap, the first paint of freshly fetched map data happens BEFORE
the ui/world await.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _render_map_body() -> str:
    src = (REPO / "aurion_web" / "js" / "world.js").read_text(encoding="utf-8")
    start = src.index("async function renderMap()")
    # up to the next top-level function declaration
    nxt = src.index("\nfunction paintMapFromData", start)
    return src[start:nxt]


def test_map_paints_before_awaiting_ui_world_v1() -> None:
    body = _render_map_body()
    i_paint = body.find("paintMapFromData(d")
    i_enrich = body.find("fetchUiWorldWithTimeout")
    assert i_paint != -1, "renderMap no longer paints the fetched map data — re-derive this test"
    assert i_enrich != -1, "renderMap no longer fetches ui/world — re-derive this test"
    assert i_paint < i_enrich, (
        "CONTRACT art.3 FAIL: renderMap awaits /api/game/ui/world (measured 2208 ms) before "
        "painting the tiles it already has from /api/game/map (measured 115 ms), so the player "
        "stares at the 'Loading map…' skeleton for the whole enrichment round-trip. Paint the "
        "tiles first, then enrich."
    )


def test_map_still_enriches_with_ui_world_after_first_paint_v1() -> None:
    """The overlay must still be applied — the fix reorders, it does not drop enrichment."""
    body = _render_map_body()
    i_enrich = body.index("fetchUiWorldWithTimeout")
    tail = body[i_enrich:]
    assert "paintMapFromData" in tail, (
        "after fetching ui/world the map must be repainted with the enrichment — otherwise the "
        "overlay silently disappears."
    )
    assert re.search(r"S\.uiWorld\s*=", tail), "the fetched uiWorld must still be cached on S"
