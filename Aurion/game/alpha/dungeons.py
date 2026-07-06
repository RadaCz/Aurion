from __future__ import annotations

import json
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional


def _sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {}


def _write_json(path: Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        from aurion_core.canonical_json import canonical_dumps
        path.write_text(canonical_dumps(obj) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def _reports_dir(workdir: str) -> Path:
    p = Path(workdir) / "reports"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _replays_dir(workdir: str) -> Path:
    p = Path(workdir) / "replays"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _dungeons_path(workdir: str) -> Path:
    return Path(workdir) / "dungeons.json"


def _heroes_path(workdir: str) -> Path:
    return Path(workdir) / "heroes.json"


def _players_path(workdir: str) -> Path:
    return Path(workdir) / "players.json"


def _villages_path(workdir: str) -> Path:
    return Path(workdir) / "villages.json"



def _poi_state_path(workdir: str) -> Path:
    return Path(workdir) / "poi_state.json"


def _load_poi_state(workdir: str) -> dict:
    doc = _read_json(_poi_state_path(workdir))
    if not doc:
        doc = {"schema_version": 1, "schema": "poi_state_v1", "items": {}}
    doc.setdefault("schema_version", 1)
    doc.setdefault("schema", "poi_state_v1")
    if not isinstance(doc.get("items"), dict):
        doc["items"] = {}
    # normalize fields
    items = doc.get("items")
    if isinstance(items, dict):
        for k, st in list(items.items()):
            if not isinstance(st, dict):
                items[k] = {}
                st = items[k]
            st["cooldown_until_tick"] = int(st.get("cooldown_until_tick") or 0)
            st["cleared_count"] = int(st.get("cleared_count") or 0)
    return doc


def _save_poi_state(workdir: str, doc: dict) -> None:
    if isinstance(doc, dict):
        doc.setdefault("schema_version", 1)
        doc.setdefault("schema", "poi_state_v1")
    _write_json(_poi_state_path(workdir), doc)


def _poi_key(x: int, y: int) -> str:
    return f"{int(x)},{int(y)}"


def _load_dungeons(workdir: str) -> Dict[str, Any]:
    p = _dungeons_path(workdir)
    doc = _read_json(p)
    if not doc:
        doc = {"schema_version": 1, "schema": "dungeons_v1", "items": []}
    doc.setdefault("schema_version", 1)
    if doc.get("schema") != "dungeons_v1":
        doc["schema"] = "dungeons_v1"
    if not isinstance(doc.get("items"), list):
        doc["items"] = []
    return doc


def _save_dungeons(workdir: str, doc: Dict[str, Any]) -> None:
    if isinstance(doc, dict):
        doc.setdefault("schema_version", 1)
        if doc.get("schema") != "dungeons_v1":
            doc["schema"] = "dungeons_v1"
    _write_json(_dungeons_path(workdir), doc)


def _load_heroes(workdir: str) -> Dict[str, Any]:
    doc = _read_json(_heroes_path(workdir))
    if not doc:
        doc = {"schema": "heroes_v1", "items": []}
    if not isinstance(doc.get("items"), list):
        doc["items"] = []
    return doc


def _save_heroes(workdir: str, doc: Dict[str, Any]) -> None:
    _write_json(_heroes_path(workdir), doc)


def _find_hero(doc: Dict[str, Any], hero_id: str) -> Optional[Dict[str, Any]]:
    for it in doc.get("items") or []:
        if isinstance(it, dict) and str(it.get("hero_id") or "") == str(hero_id):
            return it
    return None


def _get_hero(workdir: str, hero_id: str) -> Optional[Dict[str, Any]]:
    doc = _load_heroes(workdir)
    for it in doc.get("items") or []:
        if isinstance(it, dict) and str(it.get("hero_id") or "") == str(hero_id):
            return it
    return None


def _player_xy(workdir: str, player_id: str) -> tuple[int, int]:
    doc = _read_json(_players_path(workdir))
    players = doc.get("players") if isinstance(doc, dict) else None
    if isinstance(players, dict):
        p = players.get(player_id)
        if isinstance(p, dict):
            try:
                return int(p.get("x") or 0), int(p.get("y") or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                return 0, 0
    return 0, 0


def _load_villages(workdir: str) -> Dict[str, Any]:
    doc = _read_json(_villages_path(workdir))
    if not doc:
        doc = {"schema": "villages_v0", "villages": {}}
    doc.setdefault("schema", "villages_v0")
    if not isinstance(doc.get("villages"), dict):
        doc["villages"] = {}
    # normalize troops_locked
    for v in doc.get("villages", {}).values():
        if not isinstance(v, dict):
            continue
        if not isinstance(v.get("troops"), dict):
            v["troops"] = {"militia": 0, "archer": 0}
        if not isinstance(v.get("troops_locked"), dict):
            v["troops_locked"] = {"militia": 0, "archer": 0}
        for u in ("militia", "archer"):
            v["troops"][u] = int(v["troops"].get(u, 0) or 0)
            v["troops_locked"][u] = int(v["troops_locked"].get(u, 0) or 0)
    return doc


def _save_villages(workdir: str, doc: Dict[str, Any]) -> None:
    _write_json(_villages_path(workdir), doc)


def _norm_squad(obj: Any) -> Dict[str, int]:
    if not isinstance(obj, dict):
        return {"militia": 0, "archer": 0}
    out = {"militia": 0, "archer": 0}
    for u in ("militia", "archer"):
        try:
            out[u] = max(0, int(obj.get(u, 0) or 0))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            out[u] = 0
    return out


def _add_resources(village: Dict[str, Any], loot: Dict[str, int]) -> None:
    village.setdefault("resources", {})
    if not isinstance(village.get("resources"), dict):
        village["resources"] = {}
    for k, v in loot.items():
        try:
            village["resources"][k] = int(village["resources"].get(k, 0) or 0) + int(v)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            pass


def _ensure_hero_inventory(hero: Dict[str, Any]) -> None:
    if not isinstance(hero.get("inventory"), list):
        hero["inventory"] = []


def _push_items(hero: Dict[str, Any], items: List[Dict[str, Any]]) -> None:
    _ensure_hero_inventory(hero)
    inv = hero.get("inventory")
    if not isinstance(inv, list):
        return
    for it in items:
        if isinstance(it, dict):
            inv.append(it)



def _equipment_power_bonus(hero: Dict[str, Any]) -> int:
    inv = hero.get("inventory")
    if not isinstance(inv, list):
        return 0
    bonus = 0
    # Simple MVP: first tier equipment gives small power.
    for it in inv:
        if not isinstance(it, dict):
            continue
        if str(it.get("type") or "") not in ("equipment", "equipment_stub"):
            continue
        key = str(it.get("key") or "")
        if key == "archer_bow_t1":
            bonus = max(bonus, 2)
        elif key == "archer_bow_t2":
            bonus = max(bonus, 4)
        elif key == "ring_of_dust":
            bonus = max(bonus, 1)
    return int(bonus)

def _has_item_qty(hero: Dict[str, Any], *, type_: str, key: str) -> int:
    inv = hero.get("inventory")
    if not isinstance(inv, list):
        return 0
    qty = 0
    for it in inv:
        if not isinstance(it, dict):
            continue
        if str(it.get("type") or "") != str(type_):
            continue
        if str(it.get("key") or "") != str(key):
            continue
        try:
            qty += int(it.get("qty") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            qty += 0
    return int(qty)


def _player_item_qty(workdir: str, *, player_id: str, item_id: str) -> int:
    """Return qty from items.json for given player/item, or 0 on any parse/IO error."""
    wd = Path(str(workdir))
    p = wd / "items.json"
    try:
        if not p.exists():
            return 0
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return 0

    if not isinstance(obj, dict):
        return 0
    players = obj.get("players")
    if not isinstance(players, dict):
        return 0
    rec = players.get(str(player_id))
    if not isinstance(rec, dict):
        return 0
    inv = rec.get("items")
    if not isinstance(inv, dict):
        return 0
    slot = inv.get(str(item_id))
    if not isinstance(slot, dict):
        return 0
    try:
        return int(slot.get("qty") or 0)
    except (OSError, ValueError, TypeError):
        return 0


def _consume_player_item(workdir: str, *, player_id: str, item_id: str, qty: int) -> bool:
    """Consume qty from items.json for player/item. Returns True if consumed."""
    qty = int(qty or 0)
    if qty <= 0:
        return True
    wd = Path(str(workdir))
    p = wd / "items.json"
    try:
        if not p.exists():
            return False
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return False
    if not isinstance(obj, dict):
        return False
    players = obj.get("players")
    if not isinstance(players, dict):
        return False
    rec = players.get(str(player_id))
    if not isinstance(rec, dict):
        return False
    inv = rec.get("items")
    if not isinstance(inv, dict):
        return False
    slot = inv.get(str(item_id))
    if not isinstance(slot, dict):
        return False
    try:
        cur = int(slot.get("qty") or 0)
    except (OSError, ValueError, TypeError):
        return False
    if cur < qty:
        return False
    slot["qty"] = int(cur - qty)
    if int(slot.get("qty") or 0) <= 0:
        inv.pop(str(item_id), None)
    try:
        from aurion_core.canonical_json import canonical_dumps
        p.write_text(canonical_dumps(obj) + "\n", encoding="utf-8")
    except (OSError, UnicodeDecodeError, ValueError, TypeError, ImportError):
        return False
    return True
    if not isinstance(obj, dict):
        return 0
    players = obj.get("players")
    if not isinstance(players, dict):
        return 0
    rec = players.get(str(player_id))
    if not isinstance(rec, dict):
        return 0
    inv = rec.get("items")
    if not isinstance(inv, dict):
        return 0
    slot = inv.get(str(item_id))
    if not isinstance(slot, dict):
        return 0
    try:
        return int(slot.get("qty") or 0)
    except (OSError, ValueError, TypeError):
        return 0

def _consume_item(hero: Dict[str, Any], *, type_: str, key: str, qty: int) -> bool:
    qty = int(qty or 0)
    if qty <= 0:
        return True
    inv = hero.get("inventory")
    if not isinstance(inv, list):
        return False
    remaining = qty
    # consume in stable order
    for it in list(inv):
        if remaining <= 0:
            break
        if not isinstance(it, dict):
            continue
        if str(it.get("type") or "") != str(type_):
            continue
        if str(it.get("key") or "") != str(key):
            continue
        cur = int(it.get("qty") or 0)
        if cur <= 0:
            continue
        take = min(cur, remaining)
        it["qty"] = cur - take
        remaining -= take
    # cleanup zero qty
    inv[:] = [it for it in inv if not (isinstance(it, dict) and int(it.get("qty") or 0) <= 0)]
    return remaining <= 0




def _party_power(squad: Dict[str, int], *, hero_level: int = 1, equip_bonus: int = 0) -> int:
    m = int(squad.get("militia", 0) or 0)
    a = int(squad.get("archer", 0) or 0)
    lvl = max(1, int(hero_level or 1))
    return max(0, int(m) * 1 + int(a) * 2 + (lvl - 1) * 2 + int(equip_bonus))


def load_template(repo_root: Path, key: str) -> Dict[str, Any]:
    # File naming: dungeon_<key>.json (e.g. dungeon_ruins_01.json)
    p = repo_root / "game" / "content" / "dungeons" / f"dungeon_{key}.json"
    obj = _read_json(p)
    if not obj:
        return {}
    return obj


def _roll_int(seed: str) -> int:
    h = _sha256_hex(seed)
    return int(h[:8], 16)


def apply_dungeon_enter(world: Dict[str, Any], cmd: Dict[str, Any], workdir: str, repo_root: Path) -> Dict[str, Any]:
    payload = cmd.get("payload") or {}
    pid = str(cmd.get("player_id") or "")
    hero_id = str(payload.get("hero_id") or "")
    village_id = str(payload.get("village_id") or "")
    squad = _norm_squad(payload.get("squad"))
    tactic = str(payload.get("tactic") or "raid").strip().lower()
    if tactic not in ("raid", "defensive", "aggressive"):
        tactic = "raid"
    try:
        x = int(payload.get("x"))
        y = int(payload.get("y"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {"ok": False, "code": "BAD_COORDS"}

    # Player-facing travel gate: must be physically at the dungeon tile.
    px, py = _player_xy(workdir, pid)
    if int(px) != int(x) or int(py) != int(y):
        return {"ok": False, "code": "travel_required_not_at_location", "detail": {"player_xy": [int(px), int(py)], "required_xy": [int(x), int(y)]}}

    hero = _get_hero(workdir, hero_id)
    if not hero:
        return {"ok": False, "code": "HERO_NOT_FOUND"}
    if str(hero.get("owner_id") or "") != pid:
        return {"ok": False, "code": "HERO_NOT_OWNED"}

    if not village_id:
        return {"ok": False, "code": "VILLAGE_ID_MISSING"}

    # Verify POI presence FIRST (before any troop/resource checks).
    # Rationale: if the dungeon is not present, the correct failure is DUNGEON_NOT_PRESENT,
    # and we must not leak/derive errors from unrelated state (like troop availability).
    poi = payload.get("_poi") if isinstance(payload, dict) else None
    if not (isinstance(poi, dict) and poi.get("type") == "dungeon"):
        return {"ok": False, "code": "DUNGEON_NOT_PRESENT"}

    template_key = str(poi.get("key") or "")
    if not template_key:
        return {"ok": False, "code": "DUNGEON_TEMPLATE_MISSING"}

    # Validate village + reserve troops (P34)
    vdoc = _load_villages(workdir)
    vmap = vdoc.get("villages") if isinstance(vdoc.get("villages"), dict) else {}
    village = vmap.get(village_id) if isinstance(vmap, dict) else None
    if not isinstance(village, dict):
        return {"ok": False, "code": "VILLAGE_NOT_FOUND"}
    if str(village.get("owner_id") or "") != pid:
        return {"ok": False, "code": "VILLAGE_NOT_OWNED"}

    if int(squad.get("militia", 0)) <= 0 and int(squad.get("archer", 0)) <= 0:
        return {"ok": False, "code": "SQUAD_EMPTY"}

    village.setdefault("troops", {"militia": 0, "archer": 0})
    village.setdefault("troops_locked", {"militia": 0, "archer": 0})
    for u in ("militia", "archer"):
        have = int(village.get("troops", {}).get(u, 0) or 0)
        need = int(squad.get(u, 0) or 0)
        if need < 0:
            return {"ok": False, "code": "SQUAD_INVALID"}
        if have < need:
            return {"ok": False, "code": "not_enough_troops", "detail": {"unit": u, "have": have, "need": need}}

    # Reserve = subtract from troops, add to troops_locked.
    for u in ("militia", "archer"):
        need = int(squad.get(u, 0) or 0)
        if need > 0:
            village["troops"][u] = int(village["troops"].get(u, 0) or 0) - need
            village["troops_locked"][u] = int(village["troops_locked"].get(u, 0) or 0) + need

    tmpl = load_template(repo_root, template_key)
    steps = (tmpl.get("steps") or []) if isinstance(tmpl, dict) else []
    if not steps:
        # rollback reservation
        for u in ("militia", "archer"):
            need = int(squad.get(u, 0) or 0)
            if need > 0:
                village["troops"][u] = int(village["troops"].get(u, 0) or 0) + need
                village["troops_locked"][u] = max(0, int(village["troops_locked"].get(u, 0) or 0) - need)
        _save_villages(workdir, vdoc)
        return {"ok": False, "code": "DUNGEON_TEMPLATE_INVALID"}



    # P44: Tier gating (progression)
    tier = 1
    try:
        tier = int(tmpl.get("tier") or 1)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        tier = 1
    tier = max(1, min(3, int(tier)))

    hero_level = int(hero.get("level") or 1)
    equip_bonus = _equipment_power_bonus(hero)

    tick = int(world.get("tick") or 0)

    # P40.2: per-tile lockout/cooldown (prevents farming same POI)
    ps = _load_poi_state(workdir)
    st = (ps.get("items") or {}).get(_poi_key(x, y)) if isinstance(ps.get("items"), dict) else None
    if isinstance(st, dict):
        cd = int(st.get("cooldown_until_tick") or 0)
        if cd > tick:
            # rollback reservation
            for u in ("militia", "archer"):
                need = int(squad.get(u, 0) or 0)
                if need > 0:
                    village["troops"][u] = int(village["troops"].get(u, 0) or 0) + need
                    village["troops_locked"][u] = max(0, int(village["troops_locked"].get(u, 0) or 0) - need)
            _save_villages(workdir, vdoc)
            return {"ok": False, "code": "POI_COOLDOWN", "detail": {"cooldown_until_tick": cd}}

    if tier >= 2 and (hero_level < 2 and equip_bonus <= 0):
        if tier >= 3 and _player_item_qty(workdir, player_id=str(pid), item_id="key/dungeon_t3") > 0:
            pass
        else:
            # rollback reservation
            for u in ("militia", "archer"):
                need = int(squad.get(u, 0) or 0)
                if need > 0:
                    village["troops"][u] = int(village["troops"].get(u, 0) or 0) + need
                    village["troops_locked"][u] = max(0, int(village["troops_locked"].get(u, 0) or 0) - need)
            _save_villages(workdir, vdoc)
            return {"ok": False, "code": "DUNGEON_TIER_LOCKED", "detail": {"tier": tier, "requires": "hero_level>=2 OR equipment"}}

    if tier >= 3:
        if _player_item_qty(workdir, player_id=str(pid), item_id="key/dungeon_t3") <= 0:
            for u in ("militia", "archer"):
                need = int(squad.get(u, 0) or 0)
                if need > 0:
                    village["troops"][u] = int(village["troops"].get(u, 0) or 0) + need
                    village["troops_locked"][u] = max(0, int(village["troops_locked"].get(u, 0) or 0) - need)
            _save_villages(workdir, vdoc)
            return {"ok": False, "code": "DUNGEON_KEY_REQUIRED", "detail": {"tier": tier, "key": "key/dungeon_t3"}}

        # Consume 1 key from SSOT inventory.
        if not _consume_player_item(workdir, player_id=str(pid), item_id="key/dungeon_t3", qty=1):
            return {"ok": False, "code": "DUNGEON_KEY_CONSUME_FAILED", "detail": {"tier": tier, "key": "key/dungeon_t3"}}

    dungeon_id = _sha256_hex(f"dungeon|{pid}|{x}|{y}|{tick}")[:16]

    px, py = _player_xy(workdir, pid)
    travel_ticks = abs(int(px) - int(x)) + abs(int(py) - int(y))
    arrive_tick = tick + int(travel_ticks)

    doc = _load_dungeons(workdir)
    item = {
        "schema": "dungeon_run_v1",
        "dungeon_id": dungeon_id,
        "owner_id": pid,
        "hero_id": hero_id,
        "village_id": village_id,
        "tactic": tactic,
        "x": int(x),
        "y": int(y),
        "template_key": template_key,
        # P33: travel binding (TRAVELING until arrive_tick).
        "status": ("TRAVELING" if int(travel_ticks) > 0 else "ACTIVE"),
        "created_tick": tick,
        "sent_tick": tick,
        "travel_ticks": int(travel_ticks),
        "arrive_tick": int(arrive_tick),
        # legacy/compat alias
        "eta_tick": int(arrive_tick),
        "step_idx": 0,
        "squad_sent": {"militia": int(squad.get("militia", 0)), "archer": int(squad.get("archer", 0))},
        "squad_losses": {"militia": 0, "archer": 0},
        "log": [],
    }
    doc["items"].append(item)
    _save_dungeons(workdir, doc)
    _save_villages(workdir, vdoc)
    return {"ok": True, "dungeon_id": dungeon_id, "arrive_tick": int(arrive_tick), "eta_tick": int(arrive_tick), "template_key": template_key, "x": int(x), "y": int(y), "status": item["status"]}


def apply_dungeon_choose(world: Dict[str, Any], cmd: Dict[str, Any], workdir: str, repo_root: Path) -> Dict[str, Any]:
    payload = cmd.get("payload") or {}
    pid = str(cmd.get("player_id") or "")
    dungeon_id = str(payload.get("dungeon_id") or payload.get("run_id") or "")
    choice = str(payload.get("choice") or "")
    if not dungeon_id:
        return {"ok": False, "code": "MISSING_DUNGEON_ID"}
    if choice not in ("A", "B", "C"):
        return {"ok": False, "code": "BAD_CHOICE"}

    doc = _load_dungeons(workdir)
    items = doc.get("items") or []
    run = None
    for it in items:
        if isinstance(it, dict) and str(it.get("dungeon_id") or "") == dungeon_id:
            run = it
            break
    if not run:
        return {"ok": False, "code": "DUNGEON_NOT_FOUND"}
    if str(run.get("owner_id") or "") != pid:
        return {"ok": False, "code": "FORBIDDEN"}

    tick = int(world.get("tick") or 0)
    arrive_tick = int(run.get("arrive_tick") or run.get("eta_tick") or tick)
    if tick < arrive_tick:
        return {"ok": False, "code": "DUNGEON_TRAVELING", "detail": {"arrive_tick": arrive_tick}}

    # Auto-activate after arrival (no new command needed).
    if str(run.get("status") or "") == "TRAVELING":
        run["status"] = "ACTIVE"

    if str(run.get("status") or "") != "ACTIVE":
        return {"ok": False, "code": "DUNGEON_NOT_ACTIVE"}

    tmpl = load_template(repo_root, str(run.get("template_key") or ""))
    steps = (tmpl.get("steps") or []) if isinstance(tmpl, dict) else []
    step_idx = int(run.get("step_idx") or 0)
    if not (0 <= step_idx < len(steps)):
        return {"ok": False, "code": "DUNGEON_STEP_OOB"}
    step = steps[step_idx]
    if not isinstance(step, dict):
        return {"ok": False, "code": "DUNGEON_TEMPLATE_INVALID"}
    options = step.get("options") or []
    opt = None
    for o in options:
        if isinstance(o, dict) and str(o.get("id") or "") == choice:
            opt = o
            break
    if not opt:
        return {"ok": False, "code": "DUNGEON_OPTION_NOT_FOUND"}

    step_id = str(step.get("id") or f"s{step_idx}")
    roll = _roll_int(f"dungeon|{dungeon_id}|{step_id}|{choice}|{tick}")
    outcome = opt.get("outcome") if isinstance(opt.get("outcome"), dict) else {"type": "unknown"}

    # Replay (append-only, deterministic)
    replay = {
        "schema": "dungeon_replay_v0",
        "dungeon_id": dungeon_id,
        "tick": tick,
        "step_idx": step_idx,
        "step_id": step_id,
        "choice": choice,
        "roll": roll,
        "outcome": outcome,
    }
    replay_path = _replays_dir(workdir) / f"dungeon_{dungeon_id}.json"
    # store as JSONL-like list (simple): append lines for determinism
    with replay_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(replay, ensure_ascii=False, sort_keys=True) + "\n")
    replay_sha = hashlib.sha256(replay_path.read_bytes()).hexdigest()

    run_log = run.get("log") if isinstance(run.get("log"), list) else []
    run_log.append({"tick": tick, "step_id": step_id, "choice": choice, "roll": roll, "outcome": outcome})
    run["log"] = run_log

    # Advance / resolve
    resolved = False
    note = None
    if str(outcome.get("type") or "") == "end":
        resolved = True
        note = str(outcome.get("note") or "")
    else:
        run["step_idx"] = step_idx + 1
        if run["step_idx"] >= len(steps):
            resolved = True

    report = None
    if resolved:
        run["status"] = "RESOLVED"
        run["resolved_tick"] = tick

        # --- P34/P36/P39/P40/P42: apply consequences (losses + loot + items + XP) ---
        tactic = str(run.get("tactic") or "raid").strip().lower()
        squad_sent = _norm_squad(run.get("squad_sent"))

        loss_mult_milli = 1000
        loot_mult_milli = 1000
        if tactic == "aggressive":
            loss_mult_milli = 1250
            loot_mult_milli = 1150
        elif tactic == "defensive":
            loss_mult_milli = 800
            loot_mult_milli = 900

        outcome_type = str(outcome.get("type") or "").strip().lower()

        # P40.1: difficulty + party_power scaling (hazard vs reward)
        difficulty = int(tmpl.get("difficulty") or tmpl.get("tier") or 1)
        if difficulty < 1:
            difficulty = 1

        tier = 1
        try:
            tier = int(tmpl.get("tier") or difficulty or 1)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            tier = int(difficulty)
        tier = max(1, min(3, int(tier)))
        if difficulty > 3:
            difficulty = 3
        recommended_power = int(tmpl.get("recommended_power") or (difficulty * 10))
        if recommended_power <= 0:
            recommended_power = difficulty * 10

        # Hero power contribution (P42.1) + equipment bonus (P41.2 output)
        hdoc_pp = _load_heroes(workdir)
        hero_pp = _find_hero(hdoc_pp, str(run.get("hero_id") or ""))
        hero_level = 1
        equip_bonus = 0
        hero_xp_before = 0
        hero_fatigue_before = 0
        hero_wounds_before = 0
        if isinstance(hero_pp, dict):
            try:
                hero_level = int(hero_pp.get("level") or 1)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                hero_level = 1
            equip_bonus = _equipment_power_bonus(hero_pp)
            try:
                hero_xp_before = int(hero_pp.get("xp") or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                hero_xp_before = 0
            try:
                hero_fatigue_before = int(hero_pp.get("fatigue") or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                hero_fatigue_before = 0
            try:
                hero_wounds_before = int(hero_pp.get("wounds") or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                hero_wounds_before = 0

        party_power = _party_power(squad_sent, hero_level=hero_level, equip_bonus=equip_bonus)
        # risk_ratio_milli >1000 => underpowered. <1000 => overpowered.
        risk_ratio_milli = int(recommended_power) * 1000 // max(1, int(party_power))

        # Outcome base values (milli units)
        base_loss_milli = 100
        base_loot_milli = 1000
        if outcome_type == "trap":
            base_loss_milli = 250
            base_loot_milli = 400
        elif outcome_type == "fight_stub":
            base_loss_milli = 450
            base_loot_milli = 1500
        elif outcome_type == "loot":
            base_loss_milli = 80
            base_loot_milli = 1200
        elif outcome_type == "end":
            base_loss_milli = 0
            base_loot_milli = 1000

        # Power scaling (int-only, deterministic)
        loss_scale_milli = min(2000, max(600, int(risk_ratio_milli)))
        inv_risk = (1000 * 1000) // max(350, int(risk_ratio_milli))  # approx 1/risk
        loot_scale_milli = min(1400, max(350, int(inv_risk)))

        # Deterministic losses based on roll.
        jitter_milli = (roll % 21) * 10  # 0..200
        loss_rate_milli = ((int(base_loss_milli) + int(jitter_milli)) * int(loss_mult_milli) * int(loss_scale_milli)) // 1_000_000
        loss_rate_milli = min(950, max(0, int(loss_rate_milli)))

        losses = {
            "militia": min(squad_sent.get("militia", 0), (int(squad_sent.get("militia", 0)) * int(loss_rate_milli)) // 1000),
            "archer": min(squad_sent.get("archer", 0), (int(squad_sent.get("archer", 0)) * int(loss_rate_milli) * 850) // 1_000_000),
        }
        run["squad_losses"] = {"militia": int(losses["militia"]), "archer": int(losses["archer"])}

        # Loot resources (deterministic, power-scaled)
        loot_factor_milli = (int(base_loot_milli) * int(loot_mult_milli) * int(loot_scale_milli)) // 1_000_000
        loot = {
            "wood": ((10 + (roll % 31)) * int(loot_factor_milli)) // 1000,
            "clay": ((6 + ((roll // 7) % 23)) * int(loot_factor_milli)) // 1000,
        }

        # Hero XP (P42.1)
        xp_base = int(10 * int(difficulty))
        xp_bonus = max(0, min(10, (int(risk_ratio_milli) - 1000) // 200))  # underpowered => more XP
        xp_gained = int(xp_base + xp_bonus)
        hero_xp_after = max(0, int(hero_xp_before) + int(xp_gained))
        hero_level_after = max(1, 1 + (int(hero_xp_after) // 100))

        # Hero fatigue + wounds (risk sink)
        fatigue_add = max(1, int(loss_rate_milli) // 200)
        wounds_add = 1 if (int(loss_rate_milli) >= 600 and (int(roll) % 10) < 3) else 0
        hero_fatigue_after = int(hero_fatigue_before) + int(fatigue_add)
        hero_wounds_after = int(hero_wounds_before) + int(wounds_add)

        risk_ratio_str = f"{int(risk_ratio_milli)//1000}.{int(risk_ratio_milli)%1000:03d}"
# Deterministic item drops (1-2 items)
        seed_i = f"item|{int(world.get('seed') or 1)}|{dungeon_id}|{str(run.get('template_key') or '')}|{step_id}|{choice}"
        ri = _roll_int(seed_i)
        # P49: include salvage + blueprints + explicit drops from live catalogs.
        # Keep legacy items too to avoid breaking older saves/UI.

        def _catalog_scroll_keys(repo_root: Path) -> List[str]:
            p = repo_root / "game" / "content" / "magic" / "spells_v1.json"
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                doc = {}
            spells = doc.get("spells") if isinstance(doc, dict) else None
            out: List[str] = []
            if isinstance(spells, dict):
                for sid in sorted(spells.keys(), key=lambda s: str(s)):
                    sdef = spells.get(sid)
                    if isinstance(sdef, dict):
                        sk = str(sdef.get("scroll_key") or "").strip()
                        if sk:
                            out.append(sk)
            # unique + stable
            return sorted(set([str(x) for x in out if str(x)]), key=lambda s: s)

        def _catalog_perk_ids(repo_root: Path) -> List[str]:
            p = repo_root / "game" / "content" / "heroes" / "perks_v1.json"
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                doc = {}
            perks = doc.get("perks") if isinstance(doc, dict) else None
            if not isinstance(perks, dict):
                return []
            return sorted([str(k) for k in perks.keys() if isinstance(k, str) and str(k)], key=lambda s: s)

        def _catalog_tech_ids(repo_root: Path) -> List[str]:
            p = repo_root / "game" / "content" / "research" / "tech_v1.json"
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                doc = {}
            tech = doc.get("tech") if isinstance(doc, dict) else None
            if not isinstance(tech, dict):
                return []
            return sorted([str(k) for k in tech.keys() if isinstance(k, str) and str(k)], key=lambda s: s)

        scroll_keys = _catalog_scroll_keys(repo_root)
        perk_ids = _catalog_perk_ids(repo_root)
        tech_ids = _catalog_tech_ids(repo_root)

        pool = [
            ("salvage", "iron_scrap"),
            ("salvage", "leather_strip"),
            ("salvage", "rusty_sword_shard"),
            ("salvage", "old_leather_scrap"),
            ("salvage", "cracked_gem_dust"),
            ("blueprint", "bp_scout_lens"),
            ("blueprint", "bp_wall_spikes"),
            ("blueprint", "bp_keyforge"),
            ("blueprint", "bp_farm_tools"),
            ("blueprint", "bp_archer_strings"),
            ("equipment_stub", "ring_of_dust"),
        ]

        # Catalog drops: scrolls (spells), perk tokens (perks), and tech notes (research).
        # These are safe because: keys are validated by ship proof, and effects remain deterministic.
        for sk in list(scroll_keys):
            pool.append(("scroll", str(sk)))
        for pk in list(perk_ids):
            pool.append(("perk_token", str(pk)))
        for tk in list(tech_ids):
            pool.append(("tech_note", str(tk)))

        n_items = 1 if (ri % 100) < 70 else 2
        items_out: List[Dict[str, Any]] = []
        for i in range(n_items):
            idx = int(_roll_int(seed_i + f"|{i}") % len(pool))
            itype, ikey = pool[idx]
            item_id = _sha256_hex(f"{seed_i}|{i}|{itype}|{ikey}")[:16]
            items_out.append({
                "item_id": item_id,
                "type": itype,
                "key": ikey,
                "qty": 1,
                "source": {"kind": "dungeon", "dungeon_id": dungeon_id},
            })

        # Progression feel: deterministic perk points on successful resolution.
        perk_points_gain = max(0, min(2, int(tier) - 1))
        if int(difficulty) >= 2:
            perk_points_gain = min(3, int(perk_points_gain) + 1)

        # P44: Tier3 key drop from tier2 dungeons (deterministic progression; no RNG)
        if int(tier) == 2 and isinstance(hero_pp, dict):
            # Guarantee at least one T3 key per hero after first successful T2 resolution.
            _ensure_hero_inventory(hero_pp)
            inv = hero_pp.get("inventory") if isinstance(hero_pp.get("inventory"), list) else []
            already_has_key = _has_item_qty(hero_pp, type_="key", key="dungeon_key_t3") > 0
            flags = hero_pp.get("flags") if isinstance(hero_pp.get("flags"), dict) else {}
            already_minted = bool(flags.get("minted_dungeon_key_t3_once"))
            if (not already_has_key) and (not already_minted):
                item_id = _sha256_hex(f"{seed_i}|key|dungeon_key_t3|once")[:16]
                items_out.append({
                    "item_id": item_id,
                    "type": "key",
                    "key": "dungeon_key_t3",
                    "qty": 1,
                    "source": {"kind": "dungeon", "dungeon_id": dungeon_id},
                })
                flags["minted_dungeon_key_t3_once"] = True
                hero_pp["flags"] = flags

        # Effects are applied via event ledger (not direct writes).
        effects = {
            "dungeon_id": dungeon_id,
            "hero_id": str(run.get("hero_id") or ""),
            "village_id": str(run.get("village_id") or ""),
            "squad_sent": dict(squad_sent),
            "squad_losses": dict(run.get("squad_losses") or {"militia": 0, "archer": 0}),
            "loot": dict(loot),
            "items": list(items_out),
            "xp_gained": int(xp_gained),
            "perk_points_gained": int(perk_points_gain),
            "fatigue_added": int(fatigue_add),
            "wounds_added": int(wounds_add),
            "hero_xp_before": int(hero_xp_before),
            "hero_xp_after": int(hero_xp_after),
            "hero_level_after": int(hero_level_after),
            "hero_fatigue_after": int(hero_fatigue_after),
            "hero_wounds_after": int(hero_wounds_after),
        }
        report = {
            "schema": "dungeon_report_v0",
            "dungeon_id": dungeon_id,
            "player_id": pid,
            "tick": tick,
            "template_key": str(run.get("template_key") or ""),
            "x": int(run.get("x") or 0),
            "y": int(run.get("y") or 0),
            "last_step_id": step_id,
            "last_choice": choice,
            "last_roll": roll,
            "last_outcome": outcome,
            "note": note,
            "tactic_used": tactic,
            "difficulty": int(difficulty),
            "recommended_power": int(recommended_power),
            "party_power": int(party_power),
            "risk_ratio_milli": int(risk_ratio_milli),
            "risk_ratio": str(risk_ratio_str),
            "squad_sent": dict(squad_sent),
            "squad_losses": dict(run.get("squad_losses") or {"militia": 0, "archer": 0}),
            "loot": loot,
            "items": items_out,
            "effects": effects,
            "xp_gained": int(xp_gained) if 'xp_gained' in locals() else 0,
            "fatigue_added": int(fatigue_add) if 'fatigue_add' in locals() else 0,
            "wounds_added": int(wounds_add) if 'wounds_add' in locals() else 0,
            "hero_xp_after": int(hero_xp_after) if 'hero_xp_after' in locals() else None,
            "hero_level_after": int(hero_level_after) if 'hero_level_after' in locals() else None,
            "hero_fatigue_after": int(hero_fatigue_after) if 'hero_fatigue_after' in locals() else None,
            "hero_wounds_after": int(hero_wounds_after) if 'hero_wounds_after' in locals() else None,
            "replay_ref": {"path": f"replays/dungeon_{dungeon_id}.json", "sha256": replay_sha},
        }
        report_path = _reports_dir(workdir) / f"dungeon_{dungeon_id}.json"
        _write_json(report_path, report)
        run["report_ref"] = {"path": f"reports/dungeon_{dungeon_id}.json"}

        # P40.2: set POI cooldown after completion
        cooldown_ticks = int(15 * int(difficulty))
        ps = _load_poi_state(workdir)
        items_ps = ps.get("items") if isinstance(ps.get("items"), dict) else {}
        if not isinstance(items_ps, dict):
            items_ps = {}
            ps["items"] = items_ps
        pk = _poi_key(int(run.get("x") or 0), int(run.get("y") or 0))
        prev = items_ps.get(pk) if isinstance(items_ps, dict) else None
        prev_cc = int(prev.get("cleared_count") or 0) if isinstance(prev, dict) else 0
        items_ps[pk] = {
            "cooldown_until_tick": int(tick) + cooldown_ticks,
            "last_dungeon_id": dungeon_id,
            "difficulty": int(difficulty),
            "cleared_count": int(prev_cc) + 1,
        }
        _save_poi_state(workdir, ps)


    _save_dungeons(workdir, doc)
    return {
        "ok": True,
        "resolved": resolved,
        "dungeon_id": dungeon_id,
        "step_idx": int(run.get("step_idx") or 0),
        "status": str(run.get("status") or ""),
        "report": report,
        "effects": (effects if resolved else None),
        "replay_ref": (report["replay_ref"] if report else {"path": f"replays/dungeon_{dungeon_id}.json", "sha256": replay_sha}),
    }
