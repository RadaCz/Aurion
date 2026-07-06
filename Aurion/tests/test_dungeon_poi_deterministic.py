from __future__ import annotations

from game.world.map_generator import _poi_at


def test_dungeon_poi_is_deterministic() -> None:
    seed = 1
    coords = [(0,0),(1,2),(10,-3),(999,1001),(-50,77)]
    first = [(_poi_at(seed,x,y)) for (x,y) in coords]
    second = [(_poi_at(seed,x,y)) for (x,y) in coords]
    assert first == second
