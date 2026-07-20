"""Depth Loop Gate v1 — executable proof of the canonical expedition→gear depth loop.

Verdict: DEPTH_LOOP_AUTHORITY_PASS or DEPTH_LOOP_AUTHORITY_FAIL.

Proves, using only production commands + tick processing on a fresh workdir:
  1. canonical expedition resolves (EXPEDITION_SEND → ARRIVED → EXPEDITION_START
     → EXPEDITION_CHOOSE... → RESOLVED → EXPEDITION_CLAIM exactly once),
  2. reward identity is deterministic (mirror workdir, same seed/tx → same drops),
  3. expedition loot reaches the correct owner (items.json),
  4. hero value delta from expedition play (level-up → str increase),
  5. HERO_GEAR reaches the correct owner via the canonical dungeon source
     (DUNGEON_RAID clear → inventory.json; expeditions do NOT mint hero gear),
  6. equip changes an authoritative projection (status inventory.equipped),
  7. eligible salvage burns the item exactly once and mints shards exactly once,
  8. duplicate send/choose/claim/equip/salvage do not duplicate value,
  9. salvaging equipped gear and another player's gear is rejected,
 10. squad gear salvage remains forbidden (Gear Law),
 11. extra ticks after resolution do not re-mint rewards.

Exit codes: 0 PASS, 1 FAIL, 2 bad inputs.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from aurion_core.path_policy import guard_repo_write

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run
from game.mvp.world_config import load_world_config, save_world_config
from game.world.map_generator import get_tile
from game.gear import gear_law as gear_law_mod
from game.mvp.status_cli import read_status_summary

GAME_CONTRACT = Path(ROOT) / "game" / "contracts" / "game_contract_v0.json"
EXPEDITION_KEY = "tutorial_keyrun"


class GateFailure(Exception):
    def __init__(self, code: str, detail: Any = None) -> None:
        super().__init__(code)
        self.code = str(code)
        self.detail = detail


def _check(cond: bool, code: str, detail: Any = None) -> None:
    if not cond:
        raise GateFailure(code, detail)


def _read_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _tick(wd: Path, n: int = 1) -> None:
    run(str(wd), contract_path=str(GAME_CONTRACT), ticks=int(n))


def _enable_dungeon_runs(wd: Path) -> None:
    cfg = load_world_config(str(wd))
    if not isinstance(cfg, dict):
        cfg = {"schema": "world_config_v1"}
    d = cfg.get("dungeon") if isinstance(cfg.get("dungeon"), dict) else {}
    d["run_enabled"] = True
    # 2026-07-20: the live path enforces the squad cap (P10). This gate's
    # subject is the depth loop (dungeon -> gear -> salvage -> craft), not
    # party size, and it predates the cap with a 2000-unit mass party.
    # Explicit opt-out; the cap itself is pinned by test_contract_art7_*.
    d["squad_cap"] = 100000
    cfg["dungeon"] = d
    cfg.setdefault("schema", "world_config_v1")
    save_world_config(str(wd), cfg)


def _player_village_id(wd: Path, pid: str) -> str:
    vdoc = _read_json(wd / "villages.json")
    vmap = vdoc.get("villages") if isinstance(vdoc, dict) else {}
    for vid, vv in sorted(vmap.items(), key=lambda kv: str(kv[0])):
        if isinstance(vv, dict) and str(vv.get("owner_id") or "") == pid:
            return str(vid)
    raise GateFailure("missing_player_village", pid)


def _hero(wd: Path, hero_id: str) -> dict:
    hd = _read_json(wd / "heroes.json")
    for it in hd.get("items") or []:
        if isinstance(it, dict) and str(it.get("hero_id") or "") == hero_id:
            return it
    raise GateFailure("missing_hero", hero_id)


def _items_counts(wd: Path, pid: str) -> Dict[str, int]:
    p = wd / "items.json"
    if not p.exists():
        return {}
    doc = _read_json(p)
    players = doc.get("players") if isinstance(doc, dict) else {}
    rec = players.get(pid) if isinstance(players, dict) else {}
    if isinstance(rec, dict) and isinstance(rec.get("fungible"), dict):
        return {str(k): int(v or 0) for k, v in rec["fungible"].items()}
    return {}


def _expedition(wd: Path, expedition_id: str) -> dict:
    doc = _read_json(wd / "expeditions.json")
    for it in doc.get("items") or []:
        if isinstance(it, dict) and str(it.get("expedition_id") or "") == expedition_id:
            return it
    raise GateFailure("missing_expedition", expedition_id)


def _load_template(key: str) -> dict:
    p = Path(ROOT) / "game" / "content" / "expeditions" / f"{key}.json"
    return _read_json(p)


def _first_choice_id(tmpl: dict, step_id: str) -> str:
    for s in tmpl.get("steps") or []:
        if isinstance(s, dict) and str(s.get("id") or "") == step_id:
            for c in s.get("choices") or []:
                if isinstance(c, dict) and str(c.get("id") or ""):
                    return str(c.get("id"))
    raise GateFailure("expedition_step_missing_choice", step_id)


def _equipment_items(wd: Path, *, kind: Optional[str] = None) -> List[dict]:
    p = wd / "inventory.json"
    if not p.exists():
        return []
    inv = _read_json(p)
    out: List[dict] = []
    for it in inv.get("items") or []:
        if not isinstance(it, dict) or str(it.get("type") or "") != "equipment":
            continue
        if kind is not None:
            src = it.get("source") if isinstance(it.get("source"), dict) else {}
            if str(src.get("kind") or "") != kind:
                continue
        out.append(it)
    return out


def _top_up_troops(wd: Path, village_id: str) -> None:
    # Deterministic squad-state fixture (same contract as tools/demo_new_player_60s.py
    # and tests/test_dungeon_reward_mints_hero_gear_with_rarity_v1.py).
    vdoc = _read_json(wd / "villages.json")
    vmap = vdoc.get("villages") if isinstance(vdoc, dict) else {}
    v = vmap.get(village_id)
    _check(isinstance(v, dict), "missing_village_for_topup", village_id)
    v["troops"] = {"militia": 2500, "archer": 2500, "scout": 0}
    (wd / "villages.json").write_text(
        json.dumps(vdoc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def _find_low_tier_dungeon(world_seed: str) -> Tuple[int, int]:
    for x in range(-40, 41):
        for y in range(-40, 41):
            t = get_tile(x, y, world_seed)
            poi = t.get("poi") if isinstance(t, dict) else None
            if isinstance(poi, dict) and str(poi.get("type") or "") == "dungeon":
                if int(poi.get("tier") or 1) < 3:
                    return (int(x), int(y))
    raise GateFailure("missing_low_tier_dungeon_poi", world_seed)


def _run_expedition_cycle(wd: Path, pid: str, hero_id: str, vid: str, idx: int) -> dict:
    """One full canonical expedition. Returns {expedition_id, report, drops_delta}."""
    tx_send = f"gate_exp_send_{idx}"
    write_command(str(wd), pid, "EXPEDITION_SEND",
                  {"hero_id": hero_id, "expedition_key": EXPEDITION_KEY, "from_village_id": vid},
                  client_request_id=tx_send)
    _tick(wd, 1)

    edoc = _read_json(wd / "expeditions.json")
    mine = [it for it in (edoc.get("items") or [])
            if isinstance(it, dict) and str(it.get("client_request_id") or "") == tx_send
            and str(it.get("owner_id") or "") == pid]
    _check(len(mine) == 1, "expedition_send_not_persisted", tx_send)
    exp = mine[0]
    expedition_id = str(exp.get("expedition_id") or "")
    _check(bool(expedition_id), "expedition_id_missing", tx_send)

    # Duplicate send with the same tx must not create a second expedition.
    write_command(str(wd), pid, "EXPEDITION_SEND",
                  {"hero_id": hero_id, "expedition_key": EXPEDITION_KEY, "from_village_id": vid},
                  client_request_id=tx_send)
    _tick(wd, 1)
    edoc2 = _read_json(wd / "expeditions.json")
    dup = [it for it in (edoc2.get("items") or [])
           if isinstance(it, dict) and str(it.get("client_request_id") or "") == tx_send]
    _check(len(dup) == 1, "expedition_duplicate_send_created_second_run", tx_send)

    # Travel: run ticks until ARRIVED (bounded).
    for _ in range(12):
        st = str(_expedition(wd, expedition_id).get("status") or "")
        if st in ("ARRIVED", "IN_PROGRESS", "RESOLVED"):
            break
        _tick(wd, 1)
    st = str(_expedition(wd, expedition_id).get("status") or "")
    _check(st == "ARRIVED", "expedition_never_arrived", {"expedition_id": expedition_id, "status": st})

    write_command(str(wd), pid, "EXPEDITION_START", {"expedition_id": expedition_id},
                  client_request_id=f"gate_exp_start_{idx}")
    _tick(wd, 1)
    _check(str(_expedition(wd, expedition_id).get("status") or "") == "IN_PROGRESS",
           "expedition_start_failed", expedition_id)

    tmpl = _load_template(EXPEDITION_KEY)
    items_before = _items_counts(wd, pid)
    last_choice_tx = ""
    for hop in range(8):
        cur = _expedition(wd, expedition_id)
        if str(cur.get("status") or "") == "RESOLVED":
            break
        step_id = str(cur.get("current_step_id") or "")
        _check(bool(step_id), "expedition_missing_step", expedition_id)
        choice_id = _first_choice_id(tmpl, step_id)
        last_choice_tx = f"gate_exp_choose_{idx}_{hop}"
        write_command(str(wd), pid, "EXPEDITION_CHOOSE",
                      {"expedition_id": expedition_id, "choice_id": choice_id},
                      client_request_id=last_choice_tx)
        _tick(wd, 1)
    cur = _expedition(wd, expedition_id)
    _check(str(cur.get("status") or "") == "RESOLVED", "expedition_did_not_resolve",
           {"expedition_id": expedition_id, "status": cur.get("status")})

    rep_path = wd / "reports" / f"expedition_{expedition_id}.json"
    _check(rep_path.exists(), "expedition_report_missing", str(rep_path))
    report = _read_json(rep_path)

    items_after = _items_counts(wd, pid)
    drops_delta = {k: int(items_after.get(k, 0)) - int(items_before.get(k, 0))
                   for k in sorted(set(items_before) | set(items_after))
                   if int(items_after.get(k, 0)) != int(items_before.get(k, 0))}
    _check(any(v > 0 for v in drops_delta.values()), "expedition_minted_no_loot",
           {"expedition_id": expedition_id})

    # Re-sending the final CHOOSE after resolution must not re-mint.
    write_command(str(wd), pid, "EXPEDITION_CHOOSE",
                  {"expedition_id": expedition_id, "choice_id": "leave"},
                  client_request_id=f"{last_choice_tx}_replay")
    _tick(wd, 1)
    _check(_items_counts(wd, pid) == items_after, "expedition_choose_replay_minted_again",
           expedition_id)

    # Claim exactly once; duplicate claim idempotent.
    write_command(str(wd), pid, "EXPEDITION_CLAIM", {"expedition_id": expedition_id},
                  client_request_id=f"gate_exp_claim_{idx}")
    _tick(wd, 1)
    _check(bool(_expedition(wd, expedition_id).get("claimed")), "expedition_claim_failed",
           expedition_id)
    write_command(str(wd), pid, "EXPEDITION_CLAIM", {"expedition_id": expedition_id},
                  client_request_id=f"gate_exp_claim_{idx}_dup")
    _tick(wd, 1)
    _check(_items_counts(wd, pid) == items_after, "expedition_duplicate_claim_minted",
           expedition_id)

    # Extra idle ticks (restart-equivalent: every run() reloads state from disk)
    # must not re-mint resolved rewards.
    _tick(wd, 2)
    _check(_items_counts(wd, pid) == items_after, "expedition_restart_minted_again",
           expedition_id)

    return {"expedition_id": expedition_id, "report": report, "drops_delta": drops_delta}


def _setup_world(wd: Path, seed: int) -> None:
    init_workdir(str(wd), seed=int(seed), season_length_ticks=200)
    _enable_dungeon_runs(wd)


def _register(wd: Path, pid: str, x: int, y: int, tag: str) -> Tuple[str, str]:
    write_command(str(wd), pid, "REGISTER",
                  {"nickname": pid, "village_name": f"V_{pid}", "x": int(x), "y": int(y)},
                  client_request_id=f"gate_reg_{tag}")
    write_command(str(wd), pid, "HERO_CREATE", {}, client_request_id=f"gate_hero_{tag}")
    _tick(wd, 1)
    vid = _player_village_id(wd, pid)
    hero_id = f"hero_{pid}"
    _hero(wd, hero_id)
    return vid, hero_id


def run_gate(base_dir: Path, seed: int = 1) -> Dict[str, Any]:
    checks: List[str] = []
    evidence: Dict[str, Any] = {}

    def ok(name: str) -> None:
        checks.append(name)

    _check(GAME_CONTRACT.exists(), "missing_game_contract", str(GAME_CONTRACT))

    wd = base_dir / "gate_world"
    wd.mkdir(parents=True, exist_ok=True)
    _setup_world(wd, seed)
    pid, pid2 = "gate_p1", "gate_p2"
    vid, hero_id = _register(wd, pid, 0, 0, "p1")
    _, hero2_id = _register(wd, pid2, 6, 6, "p2")
    ok("fresh_world_two_players_registered")

    # --- Canonical expedition, 3 cycles (level-up value delta) -----------------
    hero_before = _hero(wd, hero_id)
    str_before = int((hero_before.get("stats") or {}).get("str") or 0)
    level_before = int(hero_before.get("level") or 1)

    cycles = [_run_expedition_cycle(wd, pid, hero_id, vid, i) for i in range(1, 4)]
    ok("expedition_resolves_and_claims_exactly_once")
    ok("expedition_duplicates_and_restart_do_not_remint")

    hero_after = _hero(wd, hero_id)
    str_after = int((hero_after.get("stats") or {}).get("str") or 0)
    level_after = int(hero_after.get("level") or 1)
    _check(level_after > level_before and str_after > str_before,
           "no_hero_value_delta_from_expeditions",
           {"level": [level_before, level_after], "str": [str_before, str_after]})
    evidence["hero_value_delta"] = {"level": [level_before, level_after],
                                    "str": [str_before, str_after]}
    ok("expedition_play_increases_authoritative_hero_stat")

    # --- Reward identity determinism: mirror world, same seed + tx ids ---------
    wd_b = base_dir / "gate_world_mirror"
    wd_b.mkdir(parents=True, exist_ok=True)
    _setup_world(wd_b, seed)
    vid_b, hero_b = _register(wd_b, pid, 0, 0, "p1")
    mirror = _run_expedition_cycle(wd_b, pid, hero_b, vid_b, 1)
    _check(mirror["drops_delta"] == cycles[0]["drops_delta"],
           "expedition_reward_identity_not_deterministic",
           {"a": cycles[0]["drops_delta"], "b": mirror["drops_delta"]})
    evidence["expedition_drops_cycle1"] = cycles[0]["drops_delta"]
    ok("expedition_reward_identity_deterministic")

    # --- Expeditions do not mint HERO_GEAR: prove the actual chain --------------
    _check(len(_equipment_items(wd)) == 0, "unexpected_equipment_from_expedition",
           [it.get("item_id") for it in _equipment_items(wd)])
    ok("expedition_reward_chain_is_resources_books_keys_no_hero_gear")

    # --- HERO_GEAR via canonical dungeon source (DUNGEON_RAID clear) ------------
    dx, dy = _find_low_tier_dungeon(str(seed))
    gear_item: Optional[dict] = None
    for i in range(1, 13):
        _top_up_troops(wd, vid)
        write_command(str(wd), pid, "DUNGEON_RAID",
                      {"x": dx, "y": dy, "troops": {"militia": 1000, "archer": 1000},
                       "choice": "hold", "from_village_id": vid},
                      client_request_id=f"gate_raid_{i}")
        _tick(wd, 1)
        drops = _equipment_items(wd, kind="dungeon_clear")
        if drops:
            gear_item = drops[0]
            break
    _check(isinstance(gear_item, dict), "dungeon_clear_minted_no_hero_gear", {"poi": [dx, dy]})
    item_id = str(gear_item.get("item_id") or "")
    slot = str(gear_item.get("slot") or "")
    rarity = str(gear_item.get("rarity") or "")
    _check(str(gear_item.get("owner_id") or "") == pid, "hero_gear_wrong_owner",
           {"item_id": item_id, "owner_id": gear_item.get("owner_id")})
    _check(bool(item_id) and slot in ("head", "body", "weapon") and bool(rarity),
           "hero_gear_identity_incomplete", gear_item)
    _check(isinstance(gear_item.get("rng_stats"), dict) and gear_item.get("rng_stats"),
           "hero_gear_missing_rng_stats", item_id)
    evidence["hero_gear"] = {"item_id": item_id, "key": gear_item.get("key"),
                             "slot": slot, "rarity": rarity}
    ok("dungeon_clear_mints_hero_gear_to_correct_owner")

    # --- Equip changes an authoritative projection ------------------------------
    status_before = read_status_summary(str(wd), player_id=pid)
    eq_before = ((status_before.get("inventory") or {}).get("equipped") or {})
    _check(slot not in eq_before, "slot_unexpectedly_pre_equipped", eq_before)

    write_command(str(wd), pid, "EQUIP_GEAR", {"item_id": item_id, "slot": slot},
                  client_request_id="gate_equip_1")
    _tick(wd, 1)
    status_eq = read_status_summary(str(wd), player_id=pid)
    eq_after = ((status_eq.get("inventory") or {}).get("equipped") or {})
    _check(str((eq_after.get(slot) or {}).get("id") or "") == item_id,
           "equip_did_not_change_projection", {"slot": slot, "equipped": eq_after})
    evidence["equip_projection_delta"] = {"before": sorted(eq_before.keys()),
                                          "after": {slot: item_id}}
    ok("equip_changes_authoritative_status_projection")

    # Duplicate equip: same state, no duplicated value.
    write_command(str(wd), pid, "EQUIP_GEAR", {"item_id": item_id, "slot": slot},
                  client_request_id="gate_equip_1_dup")
    _tick(wd, 1)
    inv_doc = _read_json(wd / "inventory.json")
    from game.gear.hero_gear_state_v1 import equipped_map

    same_ids = [it for it in (inv_doc.get("items") or [])
                if isinstance(it, dict) and str(it.get("item_id") or "") == item_id]
    _check(len(same_ids) == 1 and str(equipped_map(inv_doc, pid).get(slot) or "") == item_id,
           "duplicate_equip_duplicated_state", item_id)
    ok("duplicate_equip_does_not_duplicate_value")

    # --- Salvage of equipped gear must be rejected ------------------------------
    def _shards(hid: str) -> Dict[str, int]:
        h = _hero(wd, hid)
        rs = h.get("rarity_shards") if isinstance(h.get("rarity_shards"), dict) else {}
        return {str(k): int(v or 0) for k, v in rs.items()}

    shards_0 = _shards(hero_id)
    write_command(str(wd), pid, "SALVAGE_ITEM", {"hero_id": hero_id, "item_id": item_id},
                  client_request_id="gate_salv_equipped")
    _tick(wd, 1)
    _check(len(_equipment_items(wd, kind="dungeon_clear")) >= 1 and _shards(hero_id) == shards_0,
           "equipped_salvage_not_rejected", item_id)
    ok("salvaging_equipped_gear_rejected")

    write_command(str(wd), pid, "UNEQUIP_GEAR", {"slot": slot},
                  client_request_id="gate_unequip_1")
    _tick(wd, 1)
    inv_doc = _read_json(wd / "inventory.json")
    _check(slot not in equipped_map(inv_doc, pid), "unequip_failed", slot)
    ok("unequip_clears_slot")

    # --- Foreign-owner salvage must be rejected ---------------------------------
    write_command(str(wd), pid2, "SALVAGE_ITEM", {"hero_id": hero2_id, "item_id": item_id},
                  client_request_id="gate_salv_foreign")
    _tick(wd, 1)
    still_there = [it for it in _equipment_items(wd) if str(it.get("item_id") or "") == item_id]
    _check(len(still_there) == 1 and _shards(hero2_id) == {},
           "foreign_salvage_not_rejected", item_id)
    ok("salvaging_another_players_gear_rejected")

    # --- Eligible salvage burns once, mints shards once -------------------------
    law = gear_law_mod.load_gear_law_contract(repo_root=Path(ROOT))
    token = str(gear_law_mod.hero_salvage_yield_token(rarity=rarity, law=law) or "")
    expected_yield = int(gear_law_mod.hero_salvage_yield_amount(rarity=rarity, law=law) or 0)
    _check(bool(token) and expected_yield > 0, "gear_law_yield_unresolved", rarity)

    write_command(str(wd), pid, "SALVAGE_ITEM", {"hero_id": hero_id, "item_id": item_id},
                  client_request_id="gate_salv_ok")
    _tick(wd, 1)
    gone = [it for it in _equipment_items(wd) if str(it.get("item_id") or "") == item_id]
    shards_1 = _shards(hero_id)
    _check(len(gone) == 0, "salvage_did_not_burn_item", item_id)
    _check(shards_1.get(token, 0) == shards_0.get(token, 0) + expected_yield,
           "salvage_shards_wrong_amount",
           {"token": token, "before": shards_0, "after": shards_1, "expected": expected_yield})
    evidence["salvage"] = {"item_id": item_id, "token": token, "yield": expected_yield}
    ok("eligible_salvage_burns_once_and_mints_expected_shards_once")

    # Duplicate salvage, same tx: idempotent, no extra shards.
    write_command(str(wd), pid, "SALVAGE_ITEM", {"hero_id": hero_id, "item_id": item_id},
                  client_request_id="gate_salv_ok")
    _tick(wd, 1)
    _check(_shards(hero_id) == shards_1, "duplicate_salvage_same_tx_minted_again", item_id)
    # Duplicate salvage, new tx: item is gone -> reject, no extra shards.
    write_command(str(wd), pid, "SALVAGE_ITEM", {"hero_id": hero_id, "item_id": item_id},
                  client_request_id="gate_salv_ok_2")
    _tick(wd, 1)
    _check(_shards(hero_id) == shards_1, "duplicate_salvage_new_tx_minted_again", item_id)
    ok("duplicate_salvage_does_not_duplicate_value")

    # --- Squad gear salvage remains forbidden (Gear Law) ------------------------
    # Fixture contract shared with tests/test_salvage_inventory_json_squad_reject_v1.py:
    # seed one squad item into inventory.json to prove the rejection path.
    inv_doc = _read_json(wd / "inventory.json")
    inv_items = inv_doc.get("items") if isinstance(inv_doc.get("items"), list) else []
    inv_items.append({"item_id": "gate_squad_item", "type": "equipment",
                      "key": "wall_spikes_t1", "slot": "head", "qty": 1, "owner_id": pid})
    inv_doc["items"] = inv_items
    (wd / "inventory.json").write_text(json.dumps(
        inv_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                                       encoding="utf-8")
    write_command(str(wd), pid, "SALVAGE_ITEM", {"hero_id": hero_id, "item_id": "gate_squad_item"},
                  client_request_id="gate_salv_squad")
    _tick(wd, 1)
    inv_doc = _read_json(wd / "inventory.json")
    kept = [it for it in (inv_doc.get("items") or [])
            if isinstance(it, dict) and str(it.get("item_id") or "") == "gate_squad_item"]
    rej = wd / "reports" / "gear_law_reject_gate_squad_item.json"
    _check(len(kept) == 1 and rej.exists()
           and str(_read_json(rej).get("reason") or "") == "gear_law_squad_salvage_forbidden",
           "squad_salvage_not_forbidden", "gate_squad_item")
    _check(_shards(hero_id) == shards_1, "squad_salvage_minted_shards", "gate_squad_item")
    ok("squad_gear_salvage_remains_forbidden")

    return {"verdict": "DEPTH_LOOP_AUTHORITY_PASS", "checks": checks, "evidence": evidence}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default="", help="scratch dir (default: temp)")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()

    if args.workdir:
        base = guard_repo_write(Path(str(args.workdir)).resolve())
        base.mkdir(parents=True, exist_ok=True)
    else:
        base = Path(tempfile.mkdtemp(prefix="depth_loop_gate_"))

    try:
        result = run_gate(base, seed=int(args.seed))
    except GateFailure as e:
        print(json.dumps({"verdict": "DEPTH_LOOP_AUTHORITY_FAIL",
                          "missing_bridge": e.code, "detail": e.detail},
                         ensure_ascii=False, sort_keys=True, default=str))
        print("DEPTH_LOOP_AUTHORITY_FAIL")
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, default=str))
    print("DEPTH_LOOP_AUTHORITY_PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
