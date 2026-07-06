"""D2: single per-player hero-gear equipped authority (inventory.json).

Before D2 the equipped state was ONE global {slot: item_id} map shared by the
whole world: player B could clobber or read player A's loadout. Canonical
store is now inventory.json equipped_by_player[player_id][slot] via
game/gear/hero_gear_state_v1.py; the legacy global map is migrated exactly
once by item ownership and then emptied.
"""

from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTRACT = REPO_ROOT / "game" / "contracts" / "game_contract_v0.json"


def _rj(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _wj(p: Path, obj: dict) -> None:
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _tick(wd: Path, n: int = 1) -> None:
    for _ in range(int(n)):
        run_tick(str(wd), contract_path=str(CONTRACT))


def _item(iid: str, owner: str, *, slot: str = "weapon", key: str = "sword_uncommon",
          affix: str = "damage_boost", rarity: str = "uncommon") -> dict:
    return {"item_id": iid, "type": "equipment", "key": key, "slot": slot,
            "rarity": rarity, "affix": affix, "name": key, "qty": 1,
            "owner_id": owner, "rng_stats": {"power": 1}}


def _setup(wd: Path, *, inventory: dict) -> None:
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    for i, pid in enumerate(("pA", "pB")):
        write_command(str(wd), pid, "REGISTER",
                      {"nickname": pid, "village_name": f"V{i}", "x": i * 6, "y": 0},
                      client_request_id=f"reg_{pid}")
        write_command(str(wd), pid, "HERO_CREATE", {}, client_request_id=f"hero_{pid}")
    _tick(wd)
    _wj(wd / "inventory.json", inventory)


def _equipped_by_player(wd: Path) -> dict:
    return _rj(wd / "inventory.json").get("equipped_by_player") or {}


def test_equip_is_player_scoped_and_never_clobbers_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    _setup(wd, inventory={
        "schema": "inventory_v1",
        "items": [_item("it_A", "pA"), _item("it_B", "pB")],
        "equipped": {},
    })
    write_command(str(wd), "pA", "EQUIP_GEAR", {"item_id": "it_A", "slot": "weapon"},
                  client_request_id="eqA")
    _tick(wd)
    write_command(str(wd), "pB", "EQUIP_GEAR", {"item_id": "it_B", "slot": "weapon"},
                  client_request_id="eqB")
    _tick(wd)
    bp = _equipped_by_player(wd)
    assert (bp.get("pA") or {}).get("weapon") == "it_A", "B's equip clobbered A's slot"
    assert (bp.get("pB") or {}).get("weapon") == "it_B"

    # B cannot equip A's item.
    write_command(str(wd), "pB", "EQUIP_GEAR", {"item_id": "it_A", "slot": "weapon"},
                  client_request_id="eqB_steal")
    _tick(wd)
    bp = _equipped_by_player(wd)
    assert (bp.get("pB") or {}).get("weapon") == "it_B", "B equipped A's item"

    # B's unequip does not touch A.
    write_command(str(wd), "pB", "UNEQUIP_GEAR", {"slot": "weapon"},
                  client_request_id="uneqB")
    _tick(wd)
    bp = _equipped_by_player(wd)
    assert (bp.get("pA") or {}).get("weapon") == "it_A"
    assert not (bp.get("pB") or {}).get("weapon")

    # Duplicate equip command (same tx) and re-equip (new tx) are no-ops.
    write_command(str(wd), "pA", "EQUIP_GEAR", {"item_id": "it_A", "slot": "weapon"},
                  client_request_id="eqA")
    write_command(str(wd), "pA", "EQUIP_GEAR", {"item_id": "it_A", "slot": "weapon"},
                  client_request_id="eqA_again")
    _tick(wd)
    bp = _equipped_by_player(wd)
    assert (bp.get("pA") or {}).get("weapon") == "it_A"


def test_legacy_global_equipped_map_migrates_by_owner_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    _setup(wd, inventory={
        "schema": "inventory_v1",
        "items": [_item("it_A", "pA"), _item("it_B", "pB", slot="head", key="helmet_uncommon", affix=None)],
        # Legacy single global map: A's weapon equipped, plus a dangling ref.
        "equipped": {"weapon": "it_A", "head": "it_ghost"},
    })

    # Read-side fallback: status projection sees A's legacy equip before any write.
    from game.mvp.status_cli import read_status_summary
    stA = read_status_summary(str(wd), player_id="pA")
    assert (stA.get("inventory") or {}).get("equipped", {}).get("weapon", {}).get("id") == "it_A"
    stB = read_status_summary(str(wd), player_id="pB")
    assert "weapon" not in ((stB.get("inventory") or {}).get("equipped") or {}), \
        "B sees A's legacy equipped item"

    # First gear write migrates: A keeps weapon under pA; ghost ref dropped;
    # legacy map emptied (single truth).
    write_command(str(wd), "pB", "EQUIP_GEAR", {"item_id": "it_B", "slot": "head"},
                  client_request_id="eqB")
    _tick(wd)
    inv = _rj(wd / "inventory.json")
    assert inv.get("equipped") == {}, "legacy map must be emptied after migration"
    bp = inv.get("equipped_by_player") or {}
    assert (bp.get("pA") or {}).get("weapon") == "it_A"
    assert (bp.get("pB") or {}).get("head") == "it_B"
    assert "it_ghost" not in json.dumps(bp)


def test_salvage_lock_and_market_lock_cover_per_player_map_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    _setup(wd, inventory={
        "schema": "inventory_v1",
        "items": [_item("it_A", "pA")],
        "equipped": {},
    })
    write_command(str(wd), "pA", "EQUIP_GEAR", {"item_id": "it_A", "slot": "weapon"},
                  client_request_id="eqA")
    _tick(wd)

    # Equipped item cannot be salvaged.
    write_command(str(wd), "pA", "SALVAGE_ITEM", {"hero_id": "hero_pA", "item_id": "it_A"},
                  client_request_id="salv_locked")
    _tick(wd)
    inv = _rj(wd / "inventory.json")
    assert any(str(i.get("item_id")) == "it_A" for i in inv.get("items") or []), \
        "equipped item was salvaged"

    # After unequip, salvage burns once and mints shards once.
    write_command(str(wd), "pA", "UNEQUIP_GEAR", {"slot": "weapon"},
                  client_request_id="uneqA")
    _tick(wd)
    write_command(str(wd), "pA", "SALVAGE_ITEM", {"hero_id": "hero_pA", "item_id": "it_A"},
                  client_request_id="salv_ok")
    _tick(wd)
    inv = _rj(wd / "inventory.json")
    assert not any(str(i.get("item_id")) == "it_A" for i in inv.get("items") or [])
    hero = [h for h in _rj(wd / "heroes.json").get("items") or []
            if h.get("hero_id") == "hero_pA"][0]
    assert int((hero.get("rarity_shards") or {}).get("rare_shard") or 0) == 1


def test_status_projection_gear_blocks_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    _setup(wd, inventory={
        "schema": "inventory_v1",
        "items": [_item("it_A", "pA"),
                  _item("it_A2", "pA", slot="head", key="helmet_uncommon", affix=None)],
        "equipped": {},
    })
    write_command(str(wd), "pA", "EQUIP_GEAR", {"item_id": "it_A", "slot": "weapon"},
                  client_request_id="eqA")
    _tick(wd)

    from game.mvp.status_cli import read_status_summary
    st = read_status_summary(str(wd), player_id="pA")
    inv = st.get("inventory") or {}
    eq = inv.get("equipped") or {}
    assert eq.get("weapon", {}).get("id") == "it_A"
    assert int(eq.get("weapon", {}).get("damage_bonus_pct") or 0) == 8, \
        "server must expose the contract damage bonus on the equipped item"
    stash = {str(i.get("id")): i for i in inv.get("stash") or []}
    assert stash["it_A"]["equipped"] is True and stash["it_A"]["can_salvage"] is False
    assert stash["it_A2"]["equipped"] is False and stash["it_A2"]["can_salvage"] is True
    assert int(stash["it_A2"]["damage_bonus_pct"] or 0) == 0

    gc = st.get("gear_combat") or {}
    assert int(gc.get("damage_bonus_pct") or 0) == 8
    assert any(i.get("item_id") == "it_A" for i in gc.get("items") or [])

    cr = st.get("gear_crafting") or {}
    recipes = {str(r.get("rarity")): r for r in cr.get("recipes") or []}
    assert "uncommon" in recipes and recipes["uncommon"]["need"] > 0
    assert recipes["uncommon"]["craftable"] is False
