"""quick/raid troop resolution (deeper combat loop): commit the real army, not a single militia."""

from clients.game_api.quick_raid import resolve_raid_militia


def test_default_sends_all_available_militia():
    v = {"troops": {"militia": 7}}
    assert resolve_raid_militia(v, {}) == 7


def test_requested_count_is_clamped_to_available():
    v = {"troops": {"militia": 5}}
    assert resolve_raid_militia(v, {"militia": 3}) == 3   # honored
    assert resolve_raid_militia(v, {"militia": 99}) == 5  # clamped to available
    assert resolve_raid_militia(v, {"militia": 0}) == 5   # non-positive -> default to all


def test_empty_garrison_still_yields_one():
    assert resolve_raid_militia({"troops": {"militia": 0}}, {}) == 1
    assert resolve_raid_militia({}, {}) == 1


def test_bool_is_not_treated_as_count():
    # JSON true would be an int subclass; must not be read as a troop count.
    v = {"troops": {"militia": 4}}
    assert resolve_raid_militia(v, {"militia": True}) == 4
