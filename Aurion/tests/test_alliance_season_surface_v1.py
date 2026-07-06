"""alliance_season_surface_v1 tests."""

from game.mvp.alliance_season_surface_v1 import build_alliance_season_surface


def test_alliance_join_after_two_raids():
    doc = build_alliance_season_surface(
        "examples/game_workdir",
        player_id="p1",
        in_alliance=False,
        rank=3,
        raids_won=2,
        season_id="S1",
        ticks_left=1000,
    )
    assert doc["schema"] == "alliance_season_surface_v1"
    assert doc["alliance_join"] is not None
    assert "Sezóna S1" in (doc["headline"] or "")


def test_no_join_when_in_alliance():
    doc = build_alliance_season_surface(
        "examples/game_workdir",
        player_id="p1",
        in_alliance=True,
        rank=1,
        raids_won=5,
    )
    assert doc["alliance_join"] is None
