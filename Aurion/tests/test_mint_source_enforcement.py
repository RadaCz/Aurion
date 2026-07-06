from __future__ import annotations

from pathlib import Path

import pytest


def test_mint_items_rejects_source_not_allowed(tmp_path: Path) -> None:
    from game.mvp.minting import mint_items
    from game.mvp.tick_runner import init_workdir

    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=100)

    with pytest.raises(AssertionError):
        mint_items(
            str(wd),
            player_id="p1",
            items={"book/basic": 1},
            source="dungeon",
            source_ref="t",
            tick=1,
        )
