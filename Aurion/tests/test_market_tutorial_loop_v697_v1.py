"""v697 — NPC starter offer seeded at beta/start (GET routes read-only)."""

from __future__ import annotations

import json
from pathlib import Path

from game.mvp.market_npc_offer_v1 import NPC_TRADER_ID, ensure_npc_trader_offer, find_npc_open_offer


def test_beta_start_seeds_npc_offer_pattern():
    svc = (Path(__file__).resolve().parents[1] / "clients" / "game_api" / "service.py").read_text(encoding="utf-8")
    read_mod = (Path(__file__).resolve().parents[1] / "clients" / "game_api" / "market_read_route.py").read_text(encoding="utf-8")
    assert "ensure_npc_trader_offer" in svc
    assert "ensure_npc_trader_offer" not in read_mod


def test_ensure_npc_offer_when_market_empty(tmp_path):
    wd = tmp_path / "wd"
    wd.mkdir()
    (wd / "world.json").write_text('{"schema":"world_v0","tick":1,"seed":1}\n', encoding="utf-8")
    (wd / "market.json").write_text(
        json.dumps({"schema": "market_v0", "schema_version": 1, "seq": 1, "offers": {}}) + "\n",
        encoding="utf-8",
    )
    oid = ensure_npc_trader_offer(str(wd), world_seed=1)
    mdoc = json.loads((wd / "market.json").read_text(encoding="utf-8"))
    assert find_npc_open_offer(mdoc) == oid
    assert mdoc["offers"][oid]["creator_id"] == NPC_TRADER_ID
