from __future__ import annotations

import json
from pathlib import Path
import tempfile

import pytest

from game.mvp.market import accept_offer, MarketError


def _write(p: Path, obj: dict) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")


def test_market_journal_corruption_blocks_accept_offer_fail_closed() -> None:
    with tempfile.TemporaryDirectory() as td:
        wd = Path(td)
        _write(wd / "world.json", {"schema": "world_v0", "tick": 1, "season": {"length_ticks": 1000, "start_tick": 0}})
        _write(
            wd / "players.json",
            {"schema": "players_v0", "players": {"p1": {"id": "p1"}, "p2": {"id": "p2"}}},
        )
        _write(
            wd / "villages.json",
            {
                "schema": "villages_v0",
                "villages": {
                    "v1": {
                        "id": "v1",
                        "owner_id": "p1",
                        "x": 1,
                        "y": 1,
                        "buildings": {"market": 1},
                        "resources": {"wood": 1000, "clay": 1000, "iron": 1000, "food": 1000},
                    },
                    "v2": {
                        "id": "v2",
                        "owner_id": "p2",
                        "x": 2,
                        "y": 2,
                        "buildings": {"market": 1},
                        "resources": {"wood": 1000, "clay": 1000, "iron": 1000, "food": 1000},
                    },
                },
            },
        )
        _write(
            wd / "market.json",
            {
                "schema_version": 1,
                "schema": "market_v0",
                "seq": 1,
                "offers": {
                    "o1": {"id": "o1", "status": "OPEN", "creator_id": "p2", "give": {"wood": 10}, "get": {"clay": 10}},
                },
            },
        )
        (wd / "trade_events.jsonl").write_text("{not-json}\n", encoding="utf-8")

        with pytest.raises(MarketError) as ei:
            accept_offer(str(wd), player_id="p1", offer_id="o1", client_tx_id="tx1")
        assert ei.value.code == "market_disabled"
