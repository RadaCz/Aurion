"""claim_suggestion_v1: the next claimable tile (territory growth) is computed correctly + safely."""

from game.mvp.claim_suggestion_v1 import compute_claim_suggestion


def test_first_claim_is_a_village_neighbor():
    s = compute_claim_suggestion(village_xy=(0, 0), tile_owners={}, occupied_xy=set(), player_id="p1")
    assert s is not None
    assert abs(s["x"]) + abs(s["y"]) == 1  # Manhattan-1 from the village


def test_deterministic_nearest_then_xy():
    a = compute_claim_suggestion(village_xy=(5, 5), tile_owners={}, occupied_xy=set(), player_id="p1")
    b = compute_claim_suggestion(village_xy=(5, 5), tile_owners={}, occupied_xy=set(), player_id="p1")
    assert a == b
    # tie-break is (dist, x, y): with all 4 neighbors free, the smallest-x neighbor (4,5) wins.
    assert a == {"x": 4, "y": 5, "tiles_owned": 1}


def test_frontier_expands_with_owned_tiles():
    # Player owns (1,0); occupy the village's other 3 neighbors so the only way forward is to expand
    # from the owned tile -> the suggestion must be Manhattan-1 from (1,0) (and not the village).
    owners = {"1,0": "p1"}
    occ = {(-1, 0), (0, 1), (0, -1)}
    s = compute_claim_suggestion(village_xy=(0, 0), tile_owners=owners, occupied_xy=occ, player_id="p1")
    assert s is not None
    assert abs(s["x"] - 1) + abs(s["y"] - 0) == 1 and (s["x"], s["y"]) != (0, 0)


def test_skips_taken_and_occupied():
    owners = {"1,0": "other", "0,1": "p1"}      # (1,0) taken by another; (0,1) ours
    occ = {(-1, 0)}                              # (-1,0) has a village
    s = compute_claim_suggestion(village_xy=(0, 0), tile_owners=owners, occupied_xy=occ, player_id="p1")
    assert s is not None
    assert (s["x"], s["y"]) not in {(1, 0), (-1, 0)}            # never taken/occupied
    assert str(owners.get(f"{s['x']},{s['y']}") or "") != "other"


def test_none_without_village():
    assert compute_claim_suggestion(village_xy=None, tile_owners={}, occupied_xy=set(), player_id="p1") is None


def test_skips_malformed_tile_keys():
    owners = {"bad": "p1", "1,2,3": "other", "x,y": "other", "3,4": "p1"}
    s = compute_claim_suggestion(village_xy=(0, 0), tile_owners=owners, occupied_xy=set(), player_id="p1")
    assert s is not None
    assert (s["x"], s["y"]) != (3, 4)  # only valid taken key is 3,4 from other — we own village at 0,0
