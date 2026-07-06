from __future__ import annotations

import json
from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run
from game.client_writer import write_command
def _force_add_dungeon_t3(workdir: str, *, dungeon_id: str, x: int, y: int) -> None:
    p = Path(workdir) / "dungeons.json"
    if p.exists():
        doc = json.loads(p.read_text(encoding="utf-8"))
    else:
        doc = {"schema": "dungeons_v1", "items": []}
    items = doc.get("items")
    if not isinstance(items, list):
        items = []
        doc["items"] = items
    items[:] = [it for it in items if not (isinstance(it, dict) and str(it.get("dungeon_id") or "") == dungeon_id)]
    items.append({"dungeon_id": dungeon_id, "tier": 3, "pos": {"x": int(x), "y": int(y)}, "seed": 123})
    p.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_expedition_key_unlocks_dungeon_enter(tmp_path: Path) -> None:
    wd = str(tmp_path / "wd")
    init_workdir(wd)
    seed_demo(wd)

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v1.json")

    # Ensure a Dungeon T3 exists (SSOT) at a known location.
    dungeon_id, dx, dy = "dungeon_t3_test", 1, 1
    _force_add_dungeon_t3(wd, dungeon_id=dungeon_id, x=dx, y=dy)

    # 1) Get key from expedition (the content node is deterministic on tx_id).
    tx_id = None
    session_id = None
    for i in range(1, 2000):
        cand = f"tx_{i}"
        write_command(wd, "tg_1", "EXPEDITION_START", {"x": 0, "y": 0}, client_request_id=cand)
        run(wd, contract, ticks=1)
        # resolve node name from state
        edoc = json.loads((Path(wd) / "expeditions.json").read_text(encoding="utf-8"))
        sess = edoc.get("sessions", {}).get("tg_1") if isinstance(edoc, dict) else None
        node = sess.get("node") if isinstance(sess, dict) else None
        if str(node or "") == "ruins_cache":
            tx_id = cand
            pdoc = json.loads((Path(wd) / "players.json").read_text(encoding="utf-8"))
            exp = pdoc.get("players", {}).get("tg_1", {}).get("expedition", {})
            session_id = exp.get("session_id")
            break
    assert tx_id is not None
    assert session_id is not None

    write_command(
        wd,
        "tg_1",
        "EXPEDITION_CHOOSE",
        {"choice": "A", "session_id": str(session_id)},
        client_request_id=f"choose_{tx_id}",
    )
    run(wd, contract, ticks=1)

    # Confirm key minted into items.json.
    idoc = json.loads((Path(wd) / "items.json").read_text(encoding="utf-8"))
    slot = idoc.get("players", {}).get("tg_1", {}).get("items", {}).get("key/dungeon_t3")
    qty = int(slot.get("qty") or 0) if isinstance(slot, dict) else 0
    assert qty >= 1

    # 2) Travel to the dungeon tile.
    write_command(wd, "tg_1", "TRAVEL", {"x": dx, "y": dy}, client_request_id="travel_tx")
    for _ in range(7):
        run(wd, contract, ticks=1)

    # 3) Enter dungeon and ensure it is applied and consumes the key.
    write_command(
        wd,
        "tg_1",
        "DUNGEON_ENTER",
        {"hero_id": "hero_tg_1", "dungeon_id": dungeon_id},
        client_request_id="enter_tx",
    )
    run(wd, contract, ticks=1)

    report_path = Path(wd) / "reports" / "dungeon_enter_enter_tx.json"
    assert report_path.exists()
    rep = json.loads(report_path.read_text(encoding="utf-8"))
    assert rep.get("schema") == "dungeon_enter_report_v1"
    assert rep.get("player_id") == "tg_1"

    idoc2 = json.loads((Path(wd) / "items.json").read_text(encoding="utf-8"))
    slot2 = idoc2.get("players", {}).get("tg_1", {}).get("items", {}).get("key/dungeon_t3")
    qty2 = int(slot2.get("qty") or 0) if isinstance(slot2, dict) else 0
    assert qty2 == 0
