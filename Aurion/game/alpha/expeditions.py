from __future__ import annotations

import json
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from game.mvp.ledger import append_entry as append_ledger_entry

ALLOWED_STATS = {"str", "dex", "int"}

# Hero level is derived from total xp: level = 1 + xp // _HERO_XP_PER_LEVEL. This is the SAME
# formula heroes.py (_level_from_xp) and the dungeon tier-gate use — the single source of truth.
_HERO_XP_PER_LEVEL = 100
# Raw expedition template xp is tiny (1-18) versus the 100/level threshold, so a hero would
# need ~17 expeditions to reach level 2. Scale it (owner feel, flagged for playtest) so an early
# expedition (raw 4-6 xp) reaches level 2 in ~2-3 runs and mid-game reaches ~level 5. Tunable.
_EXPEDITION_XP_SCALE = 10


def _sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _sha256_bytes_hex(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _read_json(p: Path) -> Dict[str, Any]:
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def _write_json(p: Path, data: Dict[str, Any]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        from aurion_core.canonical_json import canonical_dumps
        p.write_text(canonical_dumps(data) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        p.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def _append_jsonl(p: Path, obj: Dict[str, Any]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        from aurion_core.canonical_json import canonical_dumps
        line = canonical_dumps(obj)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        line = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    with p.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def _heroes_path(workdir: str) -> Path:
    return Path(workdir) / "heroes.json"


def _expeditions_path(workdir: str) -> Path:
    return Path(workdir) / "expeditions.json"


def _villages_path(workdir: str) -> Path:
    return Path(workdir) / "villages.json"


def _load_villages(workdir: str) -> Dict[str, Any]:
    p = _villages_path(workdir)
    if not p.exists():
        return {"schema": "villages_v0", "villages": {}}
    obj = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        return {"schema": "villages_v0", "villages": {}}
    obj.setdefault("schema", "villages_v0")
    obj.setdefault("villages", {})
    return obj


def _save_villages(workdir: str, data: Dict[str, Any]) -> None:
    _write_json(_villages_path(workdir), data)


def _pick_loot_variant(loot_spec: Any, seed_hex: str) -> Dict[str, Any]:
    """Loot spec can be:

    - dict: {wood: 20}
    - list of variants: [{weight:1, loot:{...}}, ...]

    Selection is deterministic from seed_hex.
    """
    if isinstance(loot_spec, dict):
        return loot_spec
    if not isinstance(loot_spec, list):
        return {}
    variants = []
    total = 0
    for v in loot_spec:
        if not isinstance(v, dict):
            continue
        w = v.get("weight", 1)
        try:
            w_int = int(w)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            w_int = 1
        if w_int <= 0:
            continue
        l = v.get("loot")
        if not isinstance(l, dict) or not l:
            continue
        variants.append((w_int, l))
        total += w_int
    if not variants or total <= 0:
        return {}
    # deterministic draw
    r = int(seed_hex[:8], 16) % total
    acc = 0
    for w_int, l in variants:
        acc += w_int
        if r < acc:
            return dict(l)
    return dict(variants[-1][1])




def _pick_weighted_variant(spec: Any, seed_hex: str) -> Dict[str, Any]:
    """Pick a deterministic variant from a weighted list.

    spec formats:
      - dict: returned as-is
      - list: [{weight:int, ...}, ...]
    """
    if isinstance(spec, dict):
        return dict(spec)
    if not isinstance(spec, list):
        return {}
    variants: List[Tuple[int, Dict[str, Any]]] = []
    total = 0
    for v in spec:
        if not isinstance(v, dict):
            continue
        try:
            w_int = int(v.get("weight") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            w_int = 0
        if w_int <= 0:
            continue
        variants.append((w_int, v))
        total += w_int
    if not variants or total <= 0:
        return {}
    r = int(seed_hex[:8], 16) % total
    acc = 0
    for w_int, v in variants:
        acc += w_int
        if r < acc:
            return dict(v)
    return dict(variants[-1][1])


def _dungeon_key_drops_path(repo_root: Path) -> Path:
    return repo_root / "game" / "content" / "faucets" / "dungeon_key_drops_v1.json"


def _load_dungeon_key_drops(repo_root: Path) -> Dict[str, Any]:
    p = _dungeon_key_drops_path(repo_root)
    obj = _read_json(p)
    if not isinstance(obj, dict):
        return {"schema": "dungeon_key_drops_v1", "drops": {}}
    obj.setdefault("schema", "dungeon_key_drops_v1")
    obj.setdefault("drops", {})
    return obj


def _pick_key_from_table(repo_root: Path, table_id: str, seed_hex: str) -> Optional[str]:
    """Pick a key item_id from dungeon_key_drops_v1 table (tier_1..tier_3)."""
    doc = _load_dungeon_key_drops(repo_root)
    drops = doc.get("drops") if isinstance(doc, dict) else {}
    if not isinstance(drops, dict):
        return None
    tab = drops.get(str(table_id))
    if not isinstance(tab, list):
        return None
    variants: List[Tuple[int, Optional[str]]] = []
    total = 0
    for v in tab:
        if not isinstance(v, dict):
            continue
        try:
            w_int = int(v.get("weight") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            w_int = 0
        if w_int <= 0:
            continue
        item_id = v.get("item_id")
        item_s = None if item_id is None else str(item_id)
        variants.append((w_int, item_s))
        total += w_int
    if not variants or total <= 0:
        return None
    r = int(seed_hex[:8], 16) % total
    acc = 0
    for w_int, item_s in variants:
        acc += w_int
        if r < acc:
            return item_s
    return variants[-1][1]
def _reports_dir(workdir: str) -> Path:
    return Path(workdir) / "reports"


def _replays_dir(workdir: str) -> Path:
    return Path(workdir) / "replays"


def _templates_dir(repo_root: Path) -> Path:
    return repo_root / "game" / "content" / "expeditions"


def _index_path(repo_root: Path) -> Path:
    return _templates_dir(repo_root) / "index.json"


def load_index(repo_root: Path) -> Dict[str, Any]:
    """Load expedition template index (data-driven catalog)."""
    obj = _read_json(_index_path(repo_root))
    if not isinstance(obj, dict):
        return {"schema": "expedition_index_v1", "items": []}
    obj.setdefault("schema", "expedition_index_v1")
    obj.setdefault("items", [])
    if not isinstance(obj.get("items"), list):
        obj["items"] = []
    return obj


def _index_has_key(repo_root: Path, key: str) -> bool:
    idx = load_index(repo_root)
    for it in idx.get("items", []):
        if isinstance(it, dict) and str(it.get("key") or "") == key:
            return True
    return False


def _balance_path(repo_root: Path) -> Path:
    return repo_root / "game" / "config" / "mvp_balance.json"


def _load_balance(repo_root: Path) -> Dict[str, Any]:
    obj = _read_json(_balance_path(repo_root))
    if not isinstance(obj, dict):
        return {}
    return obj


def load_template(repo_root: Path, key: str) -> Dict[str, Any]:
    p = _templates_dir(repo_root) / f"{key}.json"
    if not p.exists():
        raise FileNotFoundError(f"missing expedition template: {key}")
    obj = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(obj, dict) or obj.get("key") != key:
        raise ValueError("invalid expedition template")
    return obj


def _find_step(tmpl: Dict[str, Any], step_id: str) -> Optional[Dict[str, Any]]:
    steps = tmpl.get("steps") or []
    if not isinstance(steps, list):
        return None
    for st in steps:
        if isinstance(st, dict) and str(st.get("id") or "") == step_id:
            return st
    return None


def _scene_from_step(step: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "step_id": step.get("id"),
        "text": step.get("text"),
        "choices": step.get("choices") or [],
        "is_end": bool(step.get("is_end") or False),
    }


def _replay_path(workdir: str, expedition_id: str) -> Path:
    return _replays_dir(workdir) / f"expedition_{expedition_id}.json"


def _audit_path(workdir: str) -> Path:
    return Path(workdir) / "ops" / "expedition_audit.jsonl"


def _audit(workdir: str, obj: Dict[str, Any]) -> None:
    obj2 = dict(obj)
    obj2.setdefault("schema", "expedition_audit_v1")
    _append_jsonl(_audit_path(workdir), obj2)

def _load_heroes(workdir: str) -> Dict[str, Any]:
    p = _heroes_path(workdir)
    if not p.exists():
        return {"schema": "heroes_v1", "items": []}
    obj = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        return {"schema": "heroes_v1", "items": []}
    obj.setdefault("schema", "heroes_v1")
    obj.setdefault("items", [])
    return obj


def _get_hero(workdir: str, hero_id: str) -> Optional[Dict[str, Any]]:
    heroes = _load_heroes(workdir)
    for it in heroes.get("items", []):
        if isinstance(it, dict) and it.get("hero_id") == hero_id:
            return it
    return None


def _load_expeditions(workdir: str) -> Dict[str, Any]:
    p = _expeditions_path(workdir)
    if not p.exists():
        return {"schema": "expeditions_v1", "items": []}
    obj = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        return {"schema": "expeditions_v1", "items": []}
    obj.setdefault("schema", "expeditions_v1")
    obj.setdefault("items", [])
    return obj


def _save_expeditions(workdir: str, data: Dict[str, Any]) -> None:
    _write_json(_expeditions_path(workdir), data)


def _find_expedition(data: Dict[str, Any], expedition_id: str) -> Optional[Dict[str, Any]]:
    for it in data.get("items", []):
        if isinstance(it, dict) and it.get("expedition_id") == expedition_id:
            return it
    return None


def _roll(world_seed: str, expedition_id: str, step_id: str, choice_id: str) -> Tuple[str, int]:
    seed = _sha256_hex(f"{world_seed}|{expedition_id}|{step_id}|{choice_id}")
    # d6 deterministic
    roll = (int(seed[:8], 16) % 6) + 1
    return seed, roll


def apply_expedition_send(
    world: Dict[str, Any],
    cmd: Dict[str, Any],
    workdir: str,
    repo_root: Path,
) -> Dict[str, Any]:
    """Create a travel expedition instance. Idempotent by client_request_id if provided."""
    payload = cmd.get("payload") or {}
    pid = cmd.get("player_id")
    hero_id = (payload.get("hero_id") or "").strip()
    key = (payload.get("expedition_key") or "").strip()
    # Idempotency key: prefer cmd.client_request_id, fallback to payload.client_request_id.
    client_req = (cmd.get("client_request_id") or payload.get("client_request_id") or "").strip()

    from_village_id = (payload.get("from_village_id") or "").strip()

    if not hero_id or not key:
        return {"ok": False, "code": "EXPEDITION_PAYLOAD_INVALID", "detail": "missing hero_id/expedition_key"}

    # Validate key via index (content pipeline).
    if not _index_has_key(repo_root, key):
        return {"ok": False, "code": "EXPEDITION_KEY_INVALID", "detail": key}

    hero = _get_hero(workdir, hero_id)
    if not hero or hero.get("owner_id") != pid:
        return {"ok": False, "code": "HERO_NOT_FOUND", "detail": hero_id}

    # from_village_id is required for normal gameplay, but unit tests and tooling may call
    # apply_expedition_send without a fully initialized workdir. In that case we fall back to:
    #   - first owned village (sorted by id) if villages.json exists
    #   - otherwise, allow send with no village gates (legacy/test mode)
    vpath = Path(workdir) / "villages.json"
    scout_hut_lvl = 0
    hq_lvl = 1
    if vpath.exists():
        try:
            vdoc = json.loads(vpath.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
            raise AssertionError("VILLAGES_CORRUPT") from e
        vmap = vdoc.get("villages") if isinstance(vdoc, dict) else None
        if not isinstance(vmap, dict):
            return {"ok": False, "code": "VILLAGES_INVALID"}

        if not from_village_id:
            owned_ids = [str(vid) for vid, vv in vmap.items() if isinstance(vv, dict) and str(vv.get("owner_id") or "") == str(pid)]
            owned_ids = sorted(owned_ids)
            if owned_ids:
                from_village_id = owned_ids[0]

        if from_village_id:
            vv = vmap.get(from_village_id)
            if not isinstance(vv, dict) or str(vv.get("owner_id") or "") != str(pid):
                return {"ok": False, "code": "VILLAGE_NOT_FOUND", "detail": from_village_id}
            bld = vv.get("buildings") if isinstance(vv.get("buildings"), dict) else {}
            try:
                scout_hut_lvl = int(bld.get("scout_hut", 0) or 0)
            except (ValueError, TypeError):
                scout_hut_lvl = 0
            try:
                hq_lvl = int(bld.get("hq", 0) or 0)
            except (ValueError, TypeError):
                hq_lvl = 0
            if hq_lvl < 1:
                return {"ok": False, "code": "EXPEDITION_HQ_REQUIRED", "detail": {"from_village_id": from_village_id}}

    # Fatigue gate (tactical pacing).
    bal = _load_balance(repo_root)
    fatigue_limit = int(bal.get("expedition_fatigue_limit") or 60)
    cur_f = int(hero.get("fatigue") or 0)
    if cur_f >= max(0, fatigue_limit):
        return {
            "ok": False,
            "code": "HERO_TOO_TIRED",
            "detail": {"fatigue": cur_f, "limit": fatigue_limit},
        }

    # Injury gate: an injured hero cannot start a new expedition until recovered.
    now_tick = int(world.get("tick", 0))
    try:
        injured_until = int(hero.get("injured_until_tick") or 0)
    except (ValueError, TypeError):
        injured_until = 0
    if injured_until > int(now_tick):
        return {"ok": False, "code": "HERO_INJURED", "detail": {"injured_until_tick": int(injured_until), "tick": int(now_tick)}}

    tmpl = load_template(repo_root, key)
    # travel ticks: template can override; otherwise balance default.
    bal_travel = int(bal.get("expedition_travel_ticks") or 2)
    travel_ticks_base = int(tmpl.get("travel_ticks") or payload.get("travel_ticks") or bal_travel)
    # Village-building bonus: scout_hut reduces expedition travel ticks (1 per level), clamped.
    reduction = max(0, int(scout_hut_lvl))
    travel_ticks = max(0, int(travel_ticks_base) - int(reduction))
    now_tick = int(world.get("tick", 0))
    arrive_tick = now_tick + max(0, travel_ticks)

    # Optional WORLD rule: hero is locked while traveling/expeditioning.
    if _hero_lock_enabled(workdir):
        heroes_doc = _load_heroes(workdir)
        for it_h in heroes_doc.get("items", []):
            if isinstance(it_h, dict) and str(it_h.get("hero_id") or "") == hero_id:
                it_h["locked_until_tick"] = max(int(it_h.get("locked_until_tick") or 0), int(arrive_tick))
                it_h["on_expedition"] = True
                break
        _write_json(_heroes_path(workdir), heroes_doc)

    data = _load_expeditions(workdir)

    # idempotent by client_request_id per player
    if client_req:
        for it in data.get("items", []):
            if isinstance(it, dict) and it.get("owner_id") == pid and it.get("client_request_id") == client_req:
                return {"ok": True, "expedition_id": it.get("expedition_id"), "idempotent": True}

    expedition_id = f"exp_{cmd.get('id') or _sha256_hex(f'{pid}|{now_tick}|{client_req}|{key}')[:12]}"
    it = {
        "expedition_id": expedition_id,
        "owner_id": pid,
        "hero_id": hero_id,
        "from_village_id": from_village_id,
        "expedition_key": key,
        "status": "SENT",
        # D&D-ish state machine (minimal v1): TRAVELING -> NODE -> RESOLVE -> RETURN.
        "phase": "TRAVELING",
        "sent_tick": now_tick,
        "arrive_tick": arrive_tick,
        "step_index": 0,
        "current_step_id": None,
        "history": [],
        "client_request_id": client_req or None,
        "tx_results": {},
    }
    data["items"].append(it)
    _save_expeditions(workdir, data)
    _audit(workdir, {
        "tick": int(now_tick),
        "type": "EXPEDITION_SEND",
        "player_id": str(pid),
        "expedition_id": expedition_id,
        "hero_id": hero_id,
        "expedition_key": key,
        "arrive_tick": int(arrive_tick),
        "client_request_id": client_req or None,
    })
    return {"ok": True, "expedition_id": expedition_id, "arrive_tick": arrive_tick, "idempotent": False}


def _hero_lock_enabled(workdir: str) -> bool:
    """World config flag: pve.hero_lock_enabled."""
    p = Path(workdir) / "world_config.json"
    if not p.exists():
        return False
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("WORLD_CONFIG_CORRUPT") from e
    pve = obj.get("pve") if isinstance(obj, dict) else None
    if not isinstance(pve, dict):
        return False
    return bool(pve.get("hero_lock_enabled", False))


def apply_expedition_start(world: Dict[str, Any], cmd: Dict[str, Any], workdir: str, repo_root: Path) -> Dict[str, Any]:
    payload = cmd.get("payload") or {}
    pid = cmd.get("player_id")
    expedition_id = (payload.get("expedition_id") or "").strip()
    client_tx_id = (payload.get("client_tx_id") or payload.get("client_request_id") or "").strip()
    if not expedition_id:
        return {"ok": False, "code": "EXPEDITION_ID_MISSING"}

    data = _load_expeditions(workdir)
    it = _find_expedition(data, expedition_id)
    if not it or it.get("owner_id") != pid:
        return {"ok": False, "code": "EXPEDITION_NOT_FOUND", "detail": expedition_id}

    now_tick = int(world.get("tick", 0))
    if now_tick < int(it.get("arrive_tick", 0)):
        return {"ok": False, "code": "EXPEDITION_NOT_ARRIVED", "detail": {"arrive_tick": it.get("arrive_tick")}}

    # Normal gameplay uses an explicit ARRIVED state (set by the tick runner) to represent the
    # notification moment. However, unit tests and some tooling call alpha functions directly.
    # If tick >= arrive_tick, we allow an implicit transition SENT -> ARRIVED.
    st = str(it.get("status") or "")
    if st == "SENT":
        if int(now_tick) >= int(it.get("arrive_tick", 0) or 0):
            it["status"] = "ARRIVED"
            st = "ARRIVED"
        else:
            return {"ok": False, "code": "EXPEDITION_NOT_READY", "detail": {"arrive_tick": it.get("arrive_tick"), "tick": int(now_tick)}}
    if st not in ("ARRIVED", "IN_PROGRESS", "RESOLVED"):
        return {"ok": False, "code": "EXPEDITION_STATE_INVALID", "detail": {"status": it.get("status")}}
    if it.get("status") in ("RESOLVED",):
        return {"ok": True, "expedition_id": expedition_id, "idempotent": True, "status": it.get("status")}

    # Idempotence per expedition: client_tx_id -> cached response.
    if client_tx_id:
        txr = it.get("tx_results")
        if isinstance(txr, dict) and client_tx_id in txr:
            prev = txr.get(client_tx_id)
            if isinstance(prev, dict):
                return dict(prev)

    tmpl = load_template(repo_root, it.get("expedition_key"))
    steps = tmpl.get("steps") or []
    if not steps:
        return {"ok": False, "code": "EXPEDITION_TEMPLATE_INVALID", "detail": "no steps"}

    step = steps[0]
    it["status"] = "IN_PROGRESS"
    it["phase"] = "NODE"
    it["current_step_id"] = step.get("id")
    it["step_index"] = 0
    _save_expeditions(workdir, data)
    # Initialize replay file (append steps on each CHOOSE).
    rp = _replay_path(workdir, expedition_id)
    if not rp.exists():
        seed_base = _sha256_hex(f"{int(world.get('seed', 1))}|{expedition_id}")
        _write_json(rp, {
            "schema": "expedition_replay_v1",
            "id": expedition_id,
            "seed_base": seed_base,
            "seed": "",
            "player_id": pid,
            "expedition_key": it.get("expedition_key"),
            "created_tick": int(world.get("tick", 0)),
            "steps": [],
        })

    scene = {
        "step_id": step.get("id"),
        "text": step.get("text"),
        "choices": step.get("choices"),
    }
    out = {"ok": True, "expedition_id": expedition_id, "scene": scene, "idempotent": False}
    if client_tx_id:
        txr = it.get("tx_results")
        if not isinstance(txr, dict):
            txr = {}
            it["tx_results"] = txr
        txr[client_tx_id] = dict(out)
        _save_expeditions(workdir, data)
    _audit(workdir, {
        "tick": int(now_tick),
        "type": "EXPEDITION_START",
        "player_id": pid,
        "expedition_id": expedition_id,
        "step_id": step.get("id"),
        "client_tx_id": client_tx_id or None,
    })
    return out

def apply_expedition_choose(world: Dict[str, Any], cmd: Dict[str, Any], workdir: str, repo_root: Path) -> Dict[str, Any]:
    payload = cmd.get("payload") or {}
    pid = cmd.get("player_id")
    expedition_id = (payload.get("expedition_id") or "").strip()
    choice_id = (payload.get("choice_id") or "").strip()
    client_tx_id = (payload.get("client_tx_id") or payload.get("client_request_id") or "").strip()
    if not expedition_id or not choice_id:
        return {"ok": False, "code": "EXPEDITION_PAYLOAD_INVALID"}

    data = _load_expeditions(workdir)
    it = _find_expedition(data, expedition_id)
    if not it or it.get("owner_id") != pid:
        return {"ok": False, "code": "EXPEDITION_NOT_FOUND", "detail": expedition_id}
    if it.get("status") != "IN_PROGRESS":
        return {"ok": False, "code": "EXPEDITION_NOT_IN_PROGRESS", "detail": it.get("status")}

    # Idempotence per expedition: client_tx_id -> cached response.
    if client_tx_id:
        txr = it.get("tx_results")
        if isinstance(txr, dict) and client_tx_id in txr:
            prev = txr.get(client_tx_id)
            if isinstance(prev, dict):
                return dict(prev)

    tmpl = load_template(repo_root, it.get("expedition_key"))
    step_id = str(it.get("current_step_id") or "")
    if not step_id:
        return {"ok": False, "code": "EXPEDITION_STATE_INVALID", "detail": "missing current_step_id"}
    step = _find_step(tmpl, step_id)
    if not step:
        return {"ok": False, "code": "EXPEDITION_TEMPLATE_INVALID", "detail": f"missing step {step_id}"}

    # Find choice
    choices = step.get("choices") or []
    ch = None
    for c in choices:
        if isinstance(c, dict) and str(c.get("id") or "") == choice_id:
            ch = c
            break
    if not ch:
        # Fallback: allow direct selection on terminal step (deterministic shortcut).
        steps = tmpl.get("steps") or []
        for s in steps:
            if not (isinstance(s, dict) and s.get("is_end")):
                continue
            for c in s.get("choices") or []:
                if isinstance(c, dict) and str(c.get("id") or "") == choice_id:
                    step = s
                    step_id = str(step.get("id") or step_id)
                    ch = c
                    break
            if ch:
                break
        if not ch:
            return {"ok": False, "code": "EXPEDITION_CHOICE_INVALID", "detail": choice_id}

    stat = str(ch.get("stat") or "").strip()
    if stat not in ALLOWED_STATS:
        return {"ok": False, "code": "EXPEDITION_STAT_INVALID", "detail": stat}
    dc = int(ch.get("dc") or 0)

    # Load heroes ONCE, mutate, then persist (avoid lost updates).
    heroes = _load_heroes(workdir)
    hero = None
    for h in heroes.get("items", []):
        if isinstance(h, dict) and h.get("hero_id") == it.get("hero_id"):
            hero = h
            break
    if not hero:
        return {"ok": False, "code": "HERO_NOT_FOUND", "detail": it.get("hero_id")}

    # Deterministic roll
    world_seed = int(world.get("seed", 1) or 1)
    seed = _sha256_hex(f"{world_seed}|{expedition_id}|{step_id}|{choice_id}")
    roll = (int(seed[:8], 16) % 6) + 1  # d6 deterministic
    stat_val = int((hero.get("stats") or {}).get(stat) or 0)
    success = (roll + stat_val) >= dc

    # Replay append (per choose)
    rp = _replay_path(workdir, expedition_id)
    if rp.exists():
        try:
            replay = json.loads(rp.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            replay = {}
    else:
        replay = {}
    if not isinstance(replay, dict):
        replay = {}
    replay.setdefault("schema", "expedition_replay_v1")
    replay.setdefault("id", expedition_id)
    replay.setdefault("steps", [])
    if not isinstance(replay.get("steps"), list):
        replay["steps"] = []

    before = {
        "level": int(hero.get("level") or 1),
        "xp": int(hero.get("xp") or 0),
        "fatigue": int(hero.get("fatigue") or 0),
        "stats": dict(hero.get("stats") or {}),
    }

    # Decide next / resolve
    is_end = bool(step.get("is_end") or False)
    next_step_id = str(ch.get("next_step_id") or "").strip()

    # Default outcome for non-final steps: no loot/xp, small fatigue on fail
    outcome: Dict[str, Any] = {}
    xp_add = 0
    fatigue_add = 0
    loot: Dict[str, Any] = {}
    drops: Dict[str, int] = {}
    boss_result: Dict[str, Any] = {}
    pity_awarded = False

    if is_end:
        rewards = tmpl.get("rewards") or {}
        outcome = rewards.get("success" if success else "fail") or {}

        # Apply fatigue (simple)
        fatigue_add = int(outcome.get("fatigue") or (0 if success else 5))
        hero["fatigue"] = int(hero.get("fatigue") or 0) + max(0, fatigue_add)

        # Apply XP + deterministic leveling.
        # Level is DERIVED from total xp (1 + xp//100) — the single formula heroes.py and the
        # dungeon tier-gate already use. The old code SPENT xp in a `while xp >= 10*level` loop
        # and wrote its own level, which heroes.py then overwrote on load: a hero at 95 xp
        # "levelled up" in the toast, then read level 1 with 100 xp destroyed. XP now only
        # accumulates. Expedition xp is scaled so ~3 early expeditions reach level 2 (the raw
        # template values are 1-18, far below the 100/level threshold used by dungeon rooms).
        xp_add = int((outcome.get("xp") or 0)) * _EXPEDITION_XP_SCALE
        hero["xp"] = int(hero.get("xp") or 0) + max(0, xp_add)
        _old_level = int(hero.get("level") or 1)
        _new_level = 1 + (int(hero.get("xp") or 0) // _HERO_XP_PER_LEVEL)
        if _new_level > _old_level:
            st = hero.setdefault("stats", {})
            st["str"] = int(st.get("str") or 0) + (_new_level - _old_level)
        hero["level"] = _new_level

        # Apply loot to first owned village deterministically
        loot = _pick_loot_variant(outcome.get("loot"), seed)
        if isinstance(loot, dict) and loot:
            villages = _load_villages(workdir)
            vs = villages.get("villages") or {}
            owned = sorted([vid for vid, vv in vs.items() if isinstance(vv, dict) and vv.get("owner_id") == pid])
            if owned:
                v = vs[owned[0]]
                res = v.setdefault("resources", {})
                for rk, rv in loot.items():
                    try:
                        add = int(rv)
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                        add = 0
                    if add > 0:
                        res[rk] = int(res.get(rk) or 0) + add
                _save_villages(workdir, villages)
        
                # SSOT drops (data-driven): outcome.drops + optional outcome.key_drop_table.

        # outcome.drops can be:
        #   - dict {"item_id": qty, ...}
        #   - list [{weight:int, items:{...}}, ...]
        picked = _pick_weighted_variant(outcome.get("drops"), seed)
        items_map = picked.get("items") if isinstance(picked.get("items"), dict) else {}
        if isinstance(items_map, dict):
            for iid, q in sorted(items_map.items()):
                try:
                    iq = int(q or 0)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                    iq = 0
                if iq > 0:
                    drops[str(iid)] = int(drops.get(str(iid), 0) or 0) + int(iq)

        # Optional dungeon key drop table (tier_1..tier_3) in game/content/faucets/dungeon_key_drops_v1.json
        key_tab = str(outcome.get("key_drop_table") or "").strip()
        if key_tab:
            kid = _pick_key_from_table(repo_root, key_tab, seed_hex=seed)
            if kid:
                drops[str(kid)] = int(drops.get(str(kid), 0) or 0) + 1

        # Optional boss (tier3) - deterministic extra gate on success
        boss_def = tmpl.get("boss") if isinstance(tmpl, dict) else None
        if success and isinstance(boss_def, dict):
            try:
                bstat = str(boss_def.get("stat") or "int").strip()
                bdc = int(boss_def.get("dc") or 0)
                if bstat not in ALLOWED_STATS:
                    raise AssertionError("EXPEDITION_BOSS_STAT_INVALID")
                if bdc <= 0:
                    raise AssertionError("EXPEDITION_BOSS_DC_INVALID")
                boss_seed = _sha256_hex(f"{seed}|boss")
                boss_roll = (int(boss_seed[:8], 16) % 6) + 1
                boss_stat_val = int((hero.get("stats") or {}).get(bstat) or 0)
                boss_success = (int(boss_roll) + int(boss_stat_val)) >= int(bdc)
                boss_result = {"ok": True, "stat": bstat, "dc": int(bdc), "roll": int(boss_roll), "stat_val": int(boss_stat_val), "success": bool(boss_success)}
                if boss_success:
                    bpicked = _pick_weighted_variant(boss_def.get("drops"), boss_seed)
                    bitems_map = bpicked.get("items") if isinstance(bpicked.get("items"), dict) else {}
                    if isinstance(bitems_map, dict):
                        for iid, q in sorted(bitems_map.items()):
                            try:
                                iq = int(q or 0)
                            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                                iq = 0
                            if iq > 0:
                                drops[str(iid)] = int(drops.get(str(iid), 0) or 0) + int(iq)
                    bkey_tab = str(boss_def.get("key_drop_table") or "").strip()
                    if bkey_tab:
                        bk = _pick_key_from_table(repo_root, bkey_tab, seed_hex=boss_seed)
                        if bk:
                            drops[str(bk)] = int(drops.get(str(bk), 0) or 0) + 1
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("EXPEDITION_BOSS_RESOLVE_FAILED") from e

        pity_awarded = False
        # Pity system (keys): deterministic, gated via world.params.pve_pity_enabled
        try:
            pve_params = world.get("params") if isinstance(world, dict) else {}
            pity_enabled = bool((pve_params or {}).get("pve_pity_enabled", False))
            pity_threshold = int((pve_params or {}).get("pve_pity_threshold", 0) or 0)
            if pity_enabled and pity_threshold > 0 and success and key_tab and not kid:
                st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
                if not isinstance(st, dict):
                    st = {}
                pb = st.get("pity_keys_by_player")
                if not isinstance(pb, dict):
                    pb = {}
                    st["pity_keys_by_player"] = pb
                pid_s = str(pid)
                ptab = pb.get(pid_s)
                if not isinstance(ptab, dict):
                    ptab = {}
                    pb[pid_s] = ptab
                cur = int(ptab.get(key_tab, 0) or 0) + 1
                if cur >= pity_threshold:
                    pity_seed = _sha256_hex(f"{seed}|pity|{key_tab}")
                    pk = _pick_key_from_table(repo_root, key_tab, seed_hex=pity_seed)
                    if pk:
                        drops[str(pk)] = int(drops.get(str(pk), 0) or 0) + 1
                        pity_awarded = True
                        ptab[key_tab] = 0
                        st["pity_keys_awarded_total"] = int(st.get("pity_keys_awarded_total", 0) or 0) + 1
                    else:
                        ptab[key_tab] = int(cur)
                else:
                    ptab[key_tab] = int(cur)
                world["stats"] = st
            elif pity_enabled and pity_threshold > 0 and success and key_tab and kid:
                # reset pity on actual key drop
                st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
                pb = st.get("pity_keys_by_player") if isinstance(st.get("pity_keys_by_player"), dict) else {}
                ptab = pb.get(str(pid)) if isinstance(pb, dict) else None
                if isinstance(ptab, dict):
                    ptab[key_tab] = 0
                    pb[str(pid)] = ptab
                    st["pity_keys_by_player"] = pb
                    world["stats"] = st
            # Generic pity for rare items (e.g., boss blueprints): tmpl.pity={category,item_id,threshold}
            pity_cfg = tmpl.get("pity") if isinstance(tmpl, dict) else None
            if pity_enabled and isinstance(pity_cfg, dict) and success:
                cat = str(pity_cfg.get("category") or "").strip()
                item_id = str(pity_cfg.get("item_id") or "").strip()
                try:
                    thr = int(pity_cfg.get("threshold") or 0)
                except (ValueError, TypeError):
                    thr = 0
                if cat and item_id and thr > 0:
                    st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
                    if not isinstance(st, dict):
                        st = {}
                    pb2 = st.get("pity_by_player")
                    if not isinstance(pb2, dict):
                        pb2 = {}
                        st["pity_by_player"] = pb2
                    pid_s = str(pid)
                    ptab2 = pb2.get(pid_s)
                    if not isinstance(ptab2, dict):
                        ptab2 = {}
                        pb2[pid_s] = ptab2
                    # Only increment when the desired item was NOT obtained
                    got_item = bool(int(drops.get(item_id, 0) or 0) > 0)
                    if not got_item:
                        cur2 = int(ptab2.get(cat, 0) or 0) + 1
                        if cur2 >= thr:
                            drops[item_id] = int(drops.get(item_id, 0) or 0) + 1
                            pity_awarded = True
                            ptab2[cat] = 0
                            st["pity_awarded_total"] = int(st.get("pity_awarded_total", 0) or 0) + 1
                        else:
                            ptab2[cat] = int(cur2)
                    else:
                        # Reset pity when the item drops normally
                        ptab2[cat] = 0
                    st["pity_by_player"] = pb2
                    world["stats"] = st
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("EXPEDITION_PITY_UPDATE_FAILED") from e
        if drops:
            from game.mvp.minting import mint_items
            mint_items(
                workdir=workdir,
                player_id=str(pid),
                items=dict(drops),
                source="expedition",
                source_ref=f"{expedition_id}|{step_id}|{choice_id}",
                tick=int(world.get("tick", 0)),
            )
        append_ledger_entry(workdir, {
            "tx_id": f"expedition_reward|{expedition_id}|{step_id}|{choice_id}",
            "tick": int(world.get("tick", 0)),
            "reason": "expedition_reward",
            "amount": dict(loot) if isinstance(loot, dict) else {},
            "from": "mint",
            "to": pid,
            "category": "reward",
            "proof_hash": None,
        })

    else:
        # Non-final step progression: on fail add small fatigue, still progress.
        if not success:
            fatigue_add = 1
            hero["fatigue"] = int(hero.get("fatigue") or 0) + fatigue_add

        # Determine next step: from choice next_step_id, else by template order.
        if not next_step_id:
            steps = tmpl.get("steps") or []
            ids = [str(s.get("id")) for s in steps if isinstance(s, dict) and s.get("id")]
            try:
                idx = ids.index(step_id)
                if idx + 1 < len(ids):
                    next_step_id = ids[idx + 1]
            except ValueError:
                next_step_id = ""

        if not next_step_id:
            return {"ok": False, "code": "EXPEDITION_TEMPLATE_INVALID", "detail": "missing next_step_id"}

        it["step_index"] = int(it.get("step_index") or 0) + 1
        it["current_step_id"] = next_step_id

    after = {
        "level": int(hero.get("level") or 1),
        "xp": int(hero.get("xp") or 0),
        "fatigue": int(hero.get("fatigue") or 0),
        "stats": dict(hero.get("stats") or {}),
    }

    replay_step = {
        "t": len(replay["steps"]),
        "step_id": step_id,
        "choice_id": choice_id,
        "seed": seed,
        "roll": roll,
        "stat": stat,
        "dc": dc,
        "stat_val": stat_val,
        "success": success,
        "before": before,
        "after": after,
        "outcome": {"xp": xp_add, "fatigue_added": fatigue_add, "loot": loot if isinstance(loot, dict) else {}, "drops": dict(drops), "boss": dict(boss_result), "pity_awarded": bool(pity_awarded)},
    }
    replay["steps"].append(replay_step)
    replay["seed"] = _sha256_hex("|".join([str(s.get("seed") or "") for s in replay.get("steps", [])]))
    _write_json(rp, replay)
    replay_sha = _sha256_bytes_hex(rp.read_bytes())

    # Persist heroes update (we mutated `heroes` in-place above)
    _write_json(_heroes_path(workdir), heroes)

    # History update
    it.setdefault("history", [])
    if isinstance(it["history"], list):
        it["history"].append({"step_id": step_id, "choice_id": choice_id, "seed": seed, "roll": roll, "success": success})

    # If not end: return next scene
    if not is_end:
        next_step = _find_step(tmpl, it.get("current_step_id"))
        if not next_step:
            return {"ok": False, "code": "EXPEDITION_TEMPLATE_INVALID", "detail": f"missing step {it.get('current_step_id')}"}
        _save_expeditions(workdir, data)
        out = {"ok": True, "resolved": False, "expedition_id": expedition_id, "scene": _scene_from_step(next_step), "replay_ref": {"path": f"replays/expedition_{expedition_id}.json", "sha256": replay_sha}}
        if client_tx_id:
            txr = it.get("tx_results")
            if not isinstance(txr, dict):
                txr = {}
                it["tx_results"] = txr
            txr[client_tx_id] = dict(out)
            _save_expeditions(workdir, data)
        _audit(workdir, {
            "tick": int(world.get("tick", 0)),
            "type": "EXPEDITION_CHOOSE",
            "player_id": pid,
            "expedition_id": expedition_id,
            "step_id": step_id,
            "choice_id": choice_id,
            "success": bool(success),
            "roll": int(roll),
            "dc": int(dc),
            "client_tx_id": client_tx_id or None,
            "resolved": False,
            "next_step_id": str(next_step.get("id") or ""),
        })
        return out

    # Resolve: write report
    it["phase"] = "RESOLVE"
    report = {
        "schema": "expedition_report_v0",
        "id": expedition_id,
        "player_id": pid,
        "tick": int(world.get("tick", 0)),
        "expedition_key": it.get("expedition_key"),
        "step_id": step_id,
        "choice_id": choice_id,
        "roll": roll,
        "success": success,
        "loot": loot,
        "drops": dict(drops) if isinstance(drops, dict) else {},
        "boss": dict(boss_result) if isinstance(boss_result, dict) else {},
        "pity_awarded": bool(pity_awarded),
        "xp": xp_add,
        "fatigue_added": max(0, fatigue_add),
        "hero_level": int(hero.get("level") or 1),
        "hero_xp": int(hero.get("xp") or 0),
        "replay_ref": {"path": f"replays/expedition_{expedition_id}.json", "sha256": replay_sha},
    }
    report_path = _reports_dir(workdir) / f"expedition_{expedition_id}.json"
    _write_json(report_path, report)

    # Minimal injury/recovery primitive (deterministic, optional).
    # Only applies on RESOLVE, never on intermediate nodes.
    if not bool(success):
        inj_ticks = 0
        # Injury duration: outcome overrides world_config.pve.injury_ticks.
        try:
            inj_ticks = int(outcome.get("injury_ticks") or 0)
        except (ValueError, TypeError):
            inj_ticks = 0
        if inj_ticks <= 0:
            try:
                from game.mvp.world_config import load_world_config
                cfg = load_world_config(workdir)
                pve = cfg.get("pve") if isinstance(cfg, dict) else {}
                inj_ticks = int((pve or {}).get("injury_ticks") or 0)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                inj_ticks = 0
        if inj_ticks <= 0:
            inj_ticks = 5
        until_tick = int(world.get("tick", 0)) + int(max(0, inj_ticks))
        hero["injured_until_tick"] = max(int(hero.get("injured_until_tick") or 0), int(until_tick))
        hero["injury_reason"] = "expedition"
        _append_jsonl(Path(workdir) / "ops" / "hero_injury_audit.jsonl", {
            "schema": "hero_injury_audit_v1",
            "tick": int(world.get("tick", 0)),
            "player_id": pid,
            "hero_id": it.get("hero_id"),
            "expedition_id": expedition_id,
            "injured_until_tick": int(hero.get("injured_until_tick") or 0),
        })

        # SSOT world.stats: injuries counter.
        try:
            from game.mvp.metrics import bump_stats_int, update_world_stats
            wpath = Path(workdir) / "world.json"
            try:
                wdoc = json.loads(wpath.read_text(encoding="utf-8")) if wpath.exists() else {"schema": "world_v0", "tick": int(world.get("tick", 0)), "stats": {}}
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                wdoc = {"schema": "world_v0", "tick": int(world.get("tick", 0)), "stats": {}}
            st = wdoc.get("stats") if isinstance(wdoc.get("stats"), dict) else {}
            if not isinstance(st, dict):
                st = {}
            bump_stats_int(st, "injuries_total", 1)
            update_world_stats(workdir, tick=int(world.get("tick", 0)), updates=st)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
            pass


    # Release hero lock at resolution.
    hero["on_expedition"] = False
    hero["locked_until_tick"] = min(int(hero.get("locked_until_tick") or 0), int(world.get("tick", 0)))

    it["status"] = "RESOLVED"
    it["phase"] = "RETURN"
    it["resolved_tick"] = int(world.get("tick", 0))
    it["report_ref"] = {"path": f"reports/expedition_{expedition_id}.json"}
    _save_expeditions(workdir, data)

    out = {"ok": True, "resolved": True, "expedition_id": expedition_id, "report": report, "replay_ref": report["replay_ref"]}
    if client_tx_id:
        txr = it.get("tx_results")
        if not isinstance(txr, dict):
            txr = {}
            it["tx_results"] = txr
        txr[client_tx_id] = dict(out)
        _save_expeditions(workdir, data)
    _audit(workdir, {
        "tick": int(world.get("tick", 0)),
        "type": "EXPEDITION_CHOOSE",
        "player_id": pid,
        "expedition_id": expedition_id,
        "step_id": step_id,
        "choice_id": choice_id,
        "success": bool(success),
        "roll": int(roll),
        "dc": int(dc),
        "client_tx_id": client_tx_id or None,
        "resolved": True,
        "replay_ref": report.get("replay_ref"),
    })
    return out
