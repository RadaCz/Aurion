"""Economy pressure brain (Smyčka 1): server-decided "why build next" from real numbers.

`summary` is the English SSOT fallback (see test_economy_pressure_i18n_v1.py for the
summary_key/summary_params i18n contract added on top, Track B style)."""

from game.mvp.economy_pressure_v1 import compute_economy_pressure


def test_storage_near_cap_recommends_warehouse():
    v = {"resources": {"wood": 1450, "clay": 100, "iron": 100, "food": 100},
         "caps": {"wood": 1500, "clay": 1500, "iron": 1500, "food": 1500},
         "production": {"wood": 15, "clay": 15, "iron": 15, "food": 15},
         "buildings": {"farm": 1, "barracks": 1}}
    items = compute_economy_pressure(v)
    assert any(it["kind"] == "storage_near_cap" and it["recommend"] == "warehouse" for it in items)


def test_missing_production_recommends_producer():
    v = {"resources": {"wood": 50, "clay": 50, "iron": 50, "food": 50},
         "caps": {"wood": 1500, "clay": 1500, "iron": 1500, "food": 1500},
         "production": {"wood": 0, "clay": 15, "iron": 15, "food": 15},
         "buildings": {"farm": 1, "barracks": 1}}
    items = compute_economy_pressure(v)
    wood = next(it for it in items if it["kind"] == "no_production" and it["recommend"] == "lumberyard")
    assert "wood" in wood["summary"]


def test_food_limits_army_when_no_farm():
    v = {"resources": {"wood": 50, "clay": 50, "iron": 50, "food": 50},
         "caps": {"wood": 1500, "clay": 1500, "iron": 1500, "food": 1500},
         "production": {"wood": 15, "clay": 15, "iron": 15, "food": 0},
         "buildings": {"farm": 0, "crop_field": 0, "barracks": 1}}
    items = compute_economy_pressure(v)
    assert any(it["kind"] == "food_limits_army" and it["recommend"] == "farm" for it in items)
    # high severity sorts first
    assert items[0]["severity"] == "high"


def test_no_barracks_flagged_low():
    v = {"resources": {"wood": 50, "clay": 50, "iron": 50, "food": 50},
         "caps": {"wood": 1500, "clay": 1500, "iron": 1500, "food": 1500},
         "production": {"wood": 15, "clay": 15, "iron": 15, "food": 15},
         "buildings": {"farm": 1, "barracks": 0}}
    items = compute_economy_pressure(v)
    assert any(it["kind"] == "no_barracks" and it["recommend"] == "barracks" for it in items)


def test_healthy_village_has_no_high_pressure():
    v = {"resources": {"wood": 300, "clay": 300, "iron": 300, "food": 300},
         "caps": {"wood": 1500, "clay": 1500, "iron": 1500, "food": 1500},
         "production": {"wood": 15, "clay": 15, "iron": 15, "food": 15},
         "buildings": {"farm": 1, "barracks": 1, "lumberyard": 1, "clay_pit": 1, "iron_mine": 1}}
    items = compute_economy_pressure(v)
    assert all(it["severity"] != "high" for it in items)
