"""Readable strategic map — the selected tile shows distance (deterministic, in
tiles) + march time (ONLY the backend's travel_ticks, no fabricated formula),
and the legend distinguishes target types (my/enemy/NPC/dungeon/oasis) in the
faction vocabulary, in both the fullscreen and panelled map.

Static source + i18n contracts (aurion_web/ only).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_distance_is_computed_march_time_only_from_backend():
    src = _read("js/world.js")
    assert "function mapTileDistanceTiles" in src
    assert "function mapTargetMarchTicks" in src
    di = src.index("function mapTileDistanceTiles")
    dbody = src[di:di + 320]
    assert "Math.max(dx,dy)" in dbody.replace(" ", ""), "distance must be Chebyshev tile distance"
    mi = src.index("function mapTargetMarchTicks")
    # inspect the executable body (after the leading comment lines)
    mbody = src[src.index("{", mi): mi + 260]
    assert "travel_ticks" in mbody
    # march time is NOT recomputed from tile distance
    assert "Math.max" not in mbody and "dx" not in mbody


def test_selected_tile_shows_distance_in_both_map_modes():
    src = _read("js/world.js")
    # both the panelled sidePanel and the fullscreen mapTileModalHtml render it
    assert src.count('data-testid="tile-distance"') >= 2
    si = src.index("function sidePanel")
    assert "mapTileDistanceTiles(tile.x,tile.y)" in src[si:si + 3000]
    mi = src.index("function mapTileModalHtml")
    assert "mapTileDistanceTiles(tile.x,tile.y)" in src[mi:mi + 1200]


def test_legend_distinguishes_target_types_and_shows_in_fullscreen():
    src = _read("js/world.js")
    assert "function renderMapLegend" in src
    for key in ("map.legendYou", "map.legendEnemy", "map.legendNpc", "map.legendDungeon", "map.oasis", "map.legendFog"):
        assert key in src, f"legend missing {key}"
    # faction-consistent swatches (mine=blue token; enemy keeps the guarded shield marker)
    assert "legend-sw-mine" in src and "enemy-shield-sw" in src
    # Rendered unconditionally in BOTH modes (never gated behind a bare if(!fullscreen)):
    # the desktop-rails work routes it to the rail (detailZone) when fullscreen and to the
    # grid wrap otherwise. Assert the exact ternary so both destinations stay covered.
    compact = src.replace(" ", "")
    assert "(fullscreen?detailZone:gridWrap).appendChild(renderMapLegend())" in compact, \
        "legend must render unconditionally — rail (detailZone) when fullscreen, grid wrap otherwise"


def test_filters_preserved():
    src = _read("js/world.js")
    assert "map-filter-bar" in src and 'dataset.testid="map-filter-"+d.k' in src.replace(" ", "")
    for k in ("all", "enemies", "owned", "npc", "dungeon", "oasis", "fog"):
        assert f'"{k}"' in src, f"filter key {k} must be preserved"


def test_map_i18n_parity():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("map.distance", "map.distanceTiles", "map.marchTicks", "map.legendNpc", "map.legendDungeon"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
