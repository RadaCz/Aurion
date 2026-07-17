"""CONTRACT art. 9 B — the NPC trader trade must survive a live world.

Click-proof follow-up to CONTRACT-9a (route fix, commit 0e042e4): on the
live launcher world a REAL exchange still died, for a cascade the tests
below pin one by one:

1. The seeded npc_trader offer expires (expires_tick ~202) but its status
   stays OPEN — `find_npc_open_offer` did not check expiry, so
   `ensure_npc_trader_offer` early-returned the dead offer forever and
   never re-seeded. Every accept died with offer_expired.
2. The trader's village/player records (v_npc_trader / npc_trader)
   VANISH on a live world: ensure wrote villages.json + players.json
   without the workdir lock, so an in-flight tick's end-of-tick persist
   clobbered them (same defect class as the camp-refill hazard fixed in
   CONTRACT-8). Accept then died with missing_village even for a fresh
   offer. Fix: ensure takes get_workdir_lock and ALWAYS upserts the
   trader records — self-healing whatever clobbered them.
3. `list_offers(status="OPEN")` listed expired offers — the market modal
   showed a dead "Přijmout" card.
"""

from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.market_npc_offer_v1 import (
    NPC_TRADER_ID,
    NPC_VILLAGE_ID,
    ensure_npc_trader_offer,
    find_npc_open_offer,
)


def test_find_npc_open_offer_skips_expired_v1():
    doc = {"offers": {"m_000001": {
        "creator_id": NPC_TRADER_ID, "status": "OPEN",
        "give": {"clay": 30}, "get": {"wood": 50},
        "created_tick": 2, "expires_tick": 202,
    }}}
    assert find_npc_open_offer(doc, current_tick=5) == "m_000001"
    assert find_npc_open_offer(doc, current_tick=202) is None, (
        "CONTRACT art.9 FAIL: an OPEN-but-expired trader offer is treated "
        "as reusable — ensure_npc_trader_offer never re-seeds and the "
        "market shows a dead offer forever."
    )


def test_ensure_self_heals_clobbered_trader_state_v1(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    contract = str(Path("game") / "contracts" / "game_contract_v0.json")

    oid1 = ensure_npc_trader_offer(str(wd), world_seed=1)
    assert oid1

    # Simulate the live-launcher clobber: a tick persists villages/players
    # WITHOUT the trader records (route write raced the ticker), and the
    # world advances past the offer's expiry.
    vp = wd / "villages.json"
    vdoc = json.loads(vp.read_text(encoding="utf-8"))
    vdoc["villages"].pop(NPC_VILLAGE_ID, None)
    vp.write_text(json.dumps(vdoc, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    pp = wd / "players.json"
    pdoc = json.loads(pp.read_text(encoding="utf-8"))
    (pdoc.get("players") or {}).pop(NPC_TRADER_ID, None)
    pp.write_text(json.dumps(pdoc, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    mp = wd / "market.json"
    mdoc = json.loads(mp.read_text(encoding="utf-8"))
    mdoc["offers"][oid1]["expires_tick"] = 1
    mp.write_text(json.dumps(mdoc, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    run_tick(str(wd), contract)
    run_tick(str(wd), contract)

    # Self-heal: ensure must re-create the trader village + player record
    # and post a FRESH offer instead of returning the expired one.
    oid2 = ensure_npc_trader_offer(str(wd), world_seed=1)
    assert oid2 and oid2 != oid1, (
        f"CONTRACT art.9 FAIL: ensure returned the expired offer {oid1!r} "
        f"instead of re-seeding."
    )
    vdoc2 = json.loads(vp.read_text(encoding="utf-8"))
    assert NPC_VILLAGE_ID in vdoc2["villages"], (
        "CONTRACT art.9 FAIL: trader village not restored — the next "
        "accept dies with missing_village."
    )
    pdoc2 = json.loads(pp.read_text(encoding="utf-8"))
    assert NPC_TRADER_ID in (pdoc2.get("players") or {})

    # And the healed offer is actually acceptable: a real player trades.
    from game.mvp.market import accept_offer
    vdoc3 = json.loads(vp.read_text(encoding="utf-8"))
    pid = "guest_heal"
    vdoc3["villages"]["v_heal"] = {
        "owner_id": pid, "x": 1, "y": 1,
        "resources": {"wood": 200, "clay": 200, "iron": 50, "food": 50},
        "buildings": {"hq": 1, "market": 1},
    }
    vp.write_text(json.dumps(vdoc3, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    res = accept_offer(str(wd), player_id=pid, offer_id=oid2, client_tx_id="t_heal")
    assert isinstance(res, dict) and res.get("ok") is True, res
    after = json.loads(vp.read_text(encoding="utf-8"))["villages"]["v_heal"]["resources"]
    assert int(after["wood"]) == 150 and int(after["clay"]) == 230, after


def test_list_offers_open_excludes_expired_v1(tmp_path):
    from game.mvp.market import list_offers

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    contract = str(Path("game") / "contracts" / "game_contract_v0.json")

    oid = ensure_npc_trader_offer(str(wd), world_seed=1)
    assert any(o["offer_id"] == oid for o in list_offers(str(wd), status="OPEN"))

    mp = wd / "market.json"
    mdoc = json.loads(mp.read_text(encoding="utf-8"))
    mdoc["offers"][oid]["expires_tick"] = 1
    mp.write_text(json.dumps(mdoc, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    run_tick(str(wd), contract)
    run_tick(str(wd), contract)

    listed = [o["offer_id"] for o in list_offers(str(wd), status="OPEN")]
    assert oid not in listed, (
        f"CONTRACT art.9 FAIL: expired offer {oid!r} still listed as OPEN — "
        f"the market modal renders a dead 'Přijmout' card (std 4: nothing "
        f"lies)."
    )
