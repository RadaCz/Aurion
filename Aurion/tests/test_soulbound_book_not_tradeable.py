from __future__ import annotations

from pathlib import Path


def test_soulbound_book_is_not_tradeable(tmp_path: Path) -> None:
    # Minimal workdir with items + market.
    wd = tmp_path / "workdir"
    wd.mkdir(parents=True, exist_ok=True)

    from game.mvp.tick_runner import init_workdir
    from game.mvp.minting import mint_items
    from game.mvp.item_market import create_offer, ItemMarketError

    init_workdir(str(wd), seed=1, season_length_ticks=100)

    # Mint a soulbound book via an allowed source.
    mint_items(
        workdir=str(wd),
        player_id="p1",
        items={"book/soulbound_doctrine_shieldwall": 1},
        source="expedition",
        source_ref="test",
        tick=0,
    )

    # Attempt to sell it on item market must fail (tradeable=false in registry).
    try:
        create_offer(
            workdir=str(wd),
            tick=0,
            player_id="p1",
            give={"book/soulbound_doctrine_shieldwall": 1},
            want={},
            want_premium=1,
            client_tx_id="tx1",
        )
    except ItemMarketError as e:
        assert str(e.code) == "item_not_tradeable"
        return

    raise AssertionError("expected ItemMarketError(item_not_tradeable)")
