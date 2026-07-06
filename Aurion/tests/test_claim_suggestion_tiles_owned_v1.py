"""claim_suggestion exposes tiles_owned for territory UI."""

from game.mvp.claim_suggestion_v1 import compute_claim_suggestion


def test_claim_suggestion_tiles_owned():
    out = compute_claim_suggestion(
        village_xy=(0, 0),
        tile_owners={"0,0": "p1", "1,0": "p1"},
        occupied_xy=set(),
        player_id="p1",
    )
    assert out is not None
    assert out["tiles_owned"] == 2
    assert "x" in out and "y" in out
