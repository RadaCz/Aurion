from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run


def _set_hero_level(workdir: str, *, hero_id: str, level: int) -> None:
    p = Path(workdir) / "heroes.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    items = doc.get("items")
    assert isinstance(items, list)
    for h in items:
        if isinstance(h, dict) and str(h.get("hero_id") or "") == hero_id:
            h["level"] = int(level)
    p.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_hero_perk_points_from_expedition_then_spend(tmp_path: Path) -> None:
    wd = str(tmp_path / "wd")
    init_workdir(wd)
    seed_demo(wd)

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v1.json")

    # Start expedition and then force the active node_id to a known content node.
    write_command(wd, "tg_1", "EXPEDITION_START", {"x": 0, "y": 0}, client_request_id="tx_start")
    run(wd, contract, ticks=1)

    p_path = Path(wd) / "players.json"
    pdoc = json.loads(p_path.read_text(encoding="utf-8"))
    pmap = pdoc.get("players")
    assert isinstance(pmap, dict)
    pobj = pmap.get("tg_1")
    assert isinstance(pobj, dict)
    ex = pobj.get("expedition")
    assert isinstance(ex, dict)
    session_id = ex.get("session_id")
    assert isinstance(session_id, str) and session_id

    # Force node_id for deterministic coverage of the key + perk-points branch.
    ex["node_id"] = "ruins_cache"
    p_path.write_text(json.dumps(pdoc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Choose the branch that mints dungeon key and awards perk points.
    write_command(
        wd,
        "tg_1",
        "EXPEDITION_CHOOSE",
        {"choice": "A", "session_id": str(session_id)},
        client_request_id="choose_tx",
    )
    run(wd, contract, ticks=1)

    # Confirm perk points were earned.
    hdoc = json.loads((Path(wd) / "heroes.json").read_text(encoding="utf-8"))
    items = hdoc.get("items")
    assert isinstance(items, list)
    hero = None
    for h in items:
        if isinstance(h, dict) and str(h.get("hero_id") or "") == "hero_tg_1":
            hero = h
            break
    assert isinstance(hero, dict)
    assert int(hero.get("perk_points_earned") or 0) >= 1
    assert int(hero.get("perk_points") or 0) >= 1

    # Spend one perk point deterministically (tx-idempotent).
    perk_tx = "perk_tx"
    write_command(
        wd,
        "tg_1",
        "HERO_PERK_SPEND",
        {"hero_id": "hero_tg_1", "perk_key": "PERK_FORESTER_I"},
        client_request_id=perk_tx,
    )
    run(wd, contract, ticks=1)

    rep_path = Path(wd) / "reports" / f"hero_perk_spend_{perk_tx}.json"
    assert rep_path.exists()
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    assert rep.get("schema") == "hero_perk_spend_report_v1"
    assert rep.get("player_id") == "tg_1"
    assert rep.get("tx_id") == perk_tx
    assert rep.get("perk_key") == "PERK_FORESTER_I"

    # Idempotency: re-issuing the same tx must not double-spend.
    write_command(
        wd,
        "tg_1",
        "HERO_PERK_SPEND",
        {"hero_id": "hero_tg_1", "perk_key": "PERK_FORESTER_I"},
        client_request_id=perk_tx,
    )
    run(wd, contract, ticks=1)

    hdoc2 = json.loads((Path(wd) / "heroes.json").read_text(encoding="utf-8"))
    items2 = hdoc2.get("items")
    assert isinstance(items2, list)
    hero2 = None
    for h in items2:
        if isinstance(h, dict) and str(h.get("hero_id") or "") == "hero_tg_1":
            hero2 = h
            break
    assert isinstance(hero2, dict)
    perks = hero2.get("perks_unlocked")
    assert isinstance(perks, list)
    assert perks.count("PERK_FORESTER_I") == 1
    assert int(hero2.get("perk_points_spent") or 0) == 1
