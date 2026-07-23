"""Dungeon-key store must be ONE store, end to end.

Severance this slice fixes: keys are SPENT (`items.spend_items` via `_consume_dungeon_key`)
and DISPLAYED (`status_cli` keys_owned) from items.json, but a key DROPPED on clear fell to
the legacy inventory.json branch whenever `dungeon_rewards_use_items` was off — even in a
world that gates entry on keys (`require_dungeon_key`). inventory.json keys are read by
nothing, so a tier-1 clear's shot at a tier-2 key vanished: it never showed in the HUD, never
opened a tier-2 dungeon, and the KEYS_SPENT tutorial step could not advance.

Fix (`dungeon_raid.py`): mint the dropped key into items.json whenever keys are gated
(`require_dungeon_key`) — the store must follow the gate. This test drives the real engine
(no mocks): a keyed tier-1 clear must land the tier-2 key in items.json, never inventory.json,
and must do so EXACTLY ONCE under command replay (Radek's mandatory duplicate-application
condition for a mint/burn slice).

Determinism: seed 123 + player 'p6' + dungeon POI (-15,-15) is a computed key-drop landing
(key_drop_seed hash falls in the tier-2-key bucket).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.world.map_generator import get_tile

pytestmark = [pytest.mark.product]


def _load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _fungible_count(items_doc: dict, player_id: str, item_id: str) -> int:
    players = items_doc.get("players") if isinstance(items_doc, dict) else {}
    st = players.get(player_id) if isinstance(players, dict) else {}
    fung = st.get("fungible") if isinstance(st, dict) else {}
    return int((fung or {}).get(item_id, 0) or 0)


def _inventory_key_items(inv_doc: dict) -> list:
    items = inv_doc.get("items") if isinstance(inv_doc, dict) else []
    if not isinstance(items, list):
        return []
    return [it for it in items if isinstance(it, dict) and str(it.get("type") or "") == "key"]


def _write_items(wd: Path, player_id: str, fungible: dict) -> None:
    wd.joinpath("items.json").write_text(
        json.dumps({"schema": "items_v1", "players": {player_id: {"fungible": fungible}}}, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def test_gated_dungeon_clear_mints_key_into_items_store_exactly_once(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=123, season_length_ticks=100)
    # require_dungeon_key ON (keys spent from items.json on entry); rewards NOT routed to items
    # explicitly — so the ONLY thing that can send the dropped key to items.json is the fix.
    (wd / "world_config.json").write_text(
        json.dumps(
            {
                "schema": "world_config_v1",
                "dungeon": {"run_enabled": True, "squad_cap": 100000},
                "pve": {"require_dungeon_key": True},
            },
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    (wd / "contract.json").write_text(
        json.dumps({"schema": "contract_v0", "world_seed": "123"}, indent=2) + "\n", encoding="utf-8"
    )

    player_id = "p6"
    write_command(
        str(wd), player_id=player_id, command_type="REGISTER",
        payload={"nickname": "KeyDrop", "village_name": "KeyVillage", "x": 5, "y": 5},
        client_request_id="reg",
    )
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # One tier-1 entry key to spend on the door (require_dungeon_key consumes it on run start).
    _write_items(wd, player_id, {"key/dungeon_t1": 1})

    villages = _load_json(wd / "villages.json")
    vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
    vid = next(
        (str(k) for k, v in sorted(vmap.items(), key=lambda kv: str(kv[0]))
         if isinstance(v, dict) and str(v.get("owner_id") or "") == player_id),
        None,
    )
    assert vid is not None

    def _restock() -> None:
        d = _load_json(wd / "villages.json")
        m = d.get("villages") if isinstance(d.get("villages"), dict) else {}
        v = m.get(vid)
        if isinstance(v, dict):
            v["troops"] = {"militia": 2500, "archer": 2500, "scout": 0}
            m[vid] = v
            d["villages"] = m
            (wd / "villages.json").write_text(json.dumps(d, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    _restock()

    dx, dy = -15, -15
    poi = get_tile(dx, dy, "123").get("poi")
    assert isinstance(poi, dict) and str(poi.get("type") or "") == "dungeon" and int(poi.get("tier") or 0) == 1

    dropped_key = "key/dungeon_t2"
    clear_cmd_id = None
    for i in range(1, 12):
        cmd_id = f"raid_{i}"
        write_command(
            str(wd), player_id=player_id, command_type="DUNGEON_RAID",
            payload={"x": dx, "y": dy, "troops": {"militia": 1000, "archer": 1000},
                     "choice": "hold", "from_village_id": vid},
            client_request_id=cmd_id,
        )
        run_tick(str(wd), contract_path=str(wd / "contract.json"))
        _restock()
        runs = (_load_json(wd / "dungeon_runs.json").get("runs") or {}) if (wd / "dungeon_runs.json").exists() else {}
        run = next(
            (r for r in runs.values() if isinstance(r, dict)
             and str(r.get("player_id") or "") == player_id
             and int(r.get("x") or 0) == dx and int(r.get("y") or 0) == dy),
            None,
        )
        if isinstance(run, dict) and str(run.get("status") or "") == "CLEARED":
            clear_cmd_id = cmd_id
            break

    assert clear_cmd_id is not None, "dungeon did not clear in the test window"

    # (1) The dropped tier-2 key landed in items.json — the store the gate + HUD actually read.
    items_after = _load_json(wd / "items.json")
    assert _fungible_count(items_after, player_id, dropped_key) == 1, (
        f"expected exactly one {dropped_key} in items.json, got "
        f"{_fungible_count(items_after, player_id, dropped_key)} (severed store not fixed)"
    )
    # (2) It did NOT fall into the orphan inventory.json key branch.
    inv_after = _load_json(wd / "inventory.json") if (wd / "inventory.json").exists() else {}
    assert _inventory_key_items(inv_after) == [], "keys must not be written to the unread inventory.json store"

    # (3) Exactly-once under replay of the resolving command (ledger dedup + CLEARED short-circuit).
    write_command(
        str(wd), player_id=player_id, command_type="DUNGEON_RAID",
        payload={"x": dx, "y": dy, "troops": {"militia": 1000, "archer": 1000},
                 "choice": "hold", "from_village_id": vid},
        client_request_id=clear_cmd_id,
    )
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    assert _fungible_count(_load_json(wd / "items.json"), player_id, dropped_key) == 1, \
        "replay of the clear command double-minted the tier key"

    # (4) A fresh command against the CLEARED dungeon mints nothing more.
    _restock()
    write_command(
        str(wd), player_id=player_id, command_type="DUNGEON_RAID",
        payload={"x": dx, "y": dy, "troops": {"militia": 1000, "archer": 1000},
                 "choice": "hold", "from_village_id": vid},
        client_request_id="raid_fresh",
    )
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    assert _fungible_count(_load_json(wd / "items.json"), player_id, dropped_key) == 1, \
        "a fresh raid on a cleared dungeon re-minted the tier key"
