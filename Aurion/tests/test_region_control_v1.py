from __future__ import annotations

from game.mvp.region_control import compute_region_scores, village_region_effects


def test_region_control_score_deterministic() -> None:
    villages = {"villages": {"v1": {"x": 0, "y": 0, "resources": {"wood": 10, "clay": 0, "iron": 0, "food": 0}, "troops": {"militia": 1}}}}
    s1 = compute_region_scores(villages, size=10)
    s2 = compute_region_scores(villages, size=10)
    assert s1 == s2


def test_region_buff_applies() -> None:
    villages = {"villages": {"v1": {"x": 0, "y": 0, "owner_id": "p1", "resources": {"wood": 1000, "clay": 0, "iron": 0, "food": 0}, "troops": {"militia": 0}}}}
    eff = village_region_effects(villages, threshold=10)
    assert eff["v1"]["prod_mult"] > 1.0


def test_overextension_penalty() -> None:
    villages = {"villages": {
        "v1": {"x": 0, "y": 0, "owner_id": "p1"},
        "v2": {"x": 20, "y": 0, "owner_id": "p1"},
        "v3": {"x": 40, "y": 0, "owner_id": "p1"},
        "v4": {"x": 60, "y": 0, "owner_id": "p1"},
    }}
    eff = village_region_effects(villages, threshold=10, max_regions=2)
    assert eff["v4"]["prod_mult"] < 1.0
