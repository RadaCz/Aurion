"""dungeon_suggestion_v1: fog-safe dungeon tile from map_guidance."""

from game.mvp.dungeon_suggestion_v1 import compute_dungeon_suggestion


def test_dungeon_from_map_guidance():
    mg = {"recommended_target": {"kind": "dungeon", "tile": {"x": 3, "y": 7}}}
    s = compute_dungeon_suggestion(map_guidance=mg)
    assert s == {"x": 3, "y": 7}


def test_skips_non_dungeon():
    mg = {"recommended_target": {"kind": "expedition", "tile": {"x": 1, "y": 1}}}
    assert compute_dungeon_suggestion(map_guidance=mg) is None


def test_requires_key_when_configured():
    mg = {"recommended_target": {"kind": "dungeon", "tile": {"x": 2, "y": 2}}}
    assert compute_dungeon_suggestion(map_guidance=mg, require_key=True, keys_owned={}) is None
    assert compute_dungeon_suggestion(map_guidance=mg, require_key=True,
                                      keys_owned={"key/dungeon_t2": 1}) == {"x": 2, "y": 2}
