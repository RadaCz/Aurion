"""Faction Doctrines v1: each faction's starting_package is applied at REGISTER spawn."""

from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json

_CONTRACT = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")


def _register(port: int, *, player_id: str, faction: str, x: int, y: int) -> None:
    st, obj, _ = http_json(
        "127.0.0.1",
        port,
        "POST",
        "/api/game/command",
        body={
            "player_id": player_id,
            "type": "REGISTER",
            "payload": {"nickname": player_id, "village_name": player_id + "_v", "x": x, "y": y, "faction_id": faction},
            "client_request_id": "reg_" + player_id,
        },
    )
    assert st == 200, (st, obj)
    assert obj.get("status") == "ok", obj


def _resources_for(wd: Path, owner: str) -> dict:
    vdoc = json.loads((wd / "villages.json").read_text("utf-8"))
    for _, vv in (vdoc.get("villages") or {}).items():
        if isinstance(vv, dict) and str(vv.get("owner_id") or "") == owner:
            return dict(vv.get("resources") or {})
    raise AssertionError(f"no village for {owner}")


def test_faction_starting_packages_applied(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=1000)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register(port, player_id="noct", faction="nocturna", x=0, y=0)
        _register(port, player_id="sylv", faction="sylvan", x=7, y=0)
        _register(port, player_id="astr", faction="astra", x=-6, y=0)

    # REGISTER is applied on the next tick.
    run_tick(str(wd), contract_path=_CONTRACT)

    noct = _resources_for(wd, "noct")
    sylv = _resources_for(wd, "sylv")
    astr = _resources_for(wd, "astr")

    # Each faction's package adds at least its declared resources on top of the base.
    assert noct.get("clay", 0) >= 200, noct      # nocturna: clay +200
    assert noct.get("iron", 0) >= 150, noct      # nocturna: iron +150
    assert sylv.get("wood", 0) >= 250, sylv      # sylvan: wood +250
    assert astr.get("food", 0) >= 300, astr      # astra: food +300

    # And the packages actually differ between factions (distinct openings).
    assert sylv.get("wood", 0) > noct.get("wood", 0), (sylv, noct)
    assert noct.get("clay", 0) > astr.get("clay", 0), (noct, astr)
