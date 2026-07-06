"""First-blood reward (Fun Sprint 1): small deterministic bonus on a player's first NPC win.

Isolated from golden baseline — only applies when `first_blood_reward_enabled` (world params),
vertical_slice alpha/demo mode, or AURION_FIRST_BLOOD_REWARD=1.

Pure builder + idempotent applier keyed by battle report id.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps

from game.mvp.world_config import load_world_config


def build_first_blood_reward(player_id: str, target_id: str, tick: int) -> Dict[str, Any]:
    """Deterministic reward spec for the first NPC win (does not mutate state)."""
    pid = str(player_id or "").strip()
    tid = str(target_id or "").strip()
    t = int(tick or 0)
    seed = hashlib.sha256(f"{pid}|{tid}|first_blood_v1".encode("utf-8")).hexdigest()
    idx = int(seed[:8], 16)
    wood = 10 + (idx % 11)
    iron = 8 + ((idx >> 4) % 9)
    return {
        "schema": "first_blood_reward_v1",
        "player_id": pid,
        "target_id": tid,
        "tick": t,
        "reward_id": f"fb_{seed[:12]}",
        "resources": {"wood": int(wood), "iron": int(iron)},
        "hero_xp": 25,
        "shards": {"common": 1},
        "unlock_hint": "Velitel získá XP — probuď ho v záložce Army.",
    }


def first_blood_reward_enabled(workdir: str) -> bool:
    if str(os.environ.get("AURION_FIRST_BLOOD_REWARD") or "").strip().lower() in ("1", "true", "yes", "on"):
        return True
    try:
        cfg = load_world_config(workdir)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
        cfg = {}
    params = cfg.get("params") if isinstance(cfg.get("params"), dict) else {}
    if bool(params.get("first_blood_reward_enabled")):
        return True
    vs = cfg.get("vertical_slice") if isinstance(cfg.get("vertical_slice"), dict) else {}
    if bool(vs.get("first_blood_reward_enabled")):
        return True
    return bool(vs.get("enabled"))


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        return default


def _write_json_atomic(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(canonical_dumps(obj), encoding="utf-8")
    tmp.replace(p)


def apply_first_blood_reward_if_needed(workdir: str, rep: Dict[str, Any]) -> Dict[str, Any]:
    """Grant first-blood bonus once per player on their first NPC win (idempotent by report id)."""
    if not first_blood_reward_enabled(workdir):
        return rep
    if not isinstance(rep, dict) or rep.get("schema") != "battle_report_v1":
        return rep
    if str(rep.get("winner") or "") != "ATTACKER":
        return rep
    to_vid = str(rep.get("to") or "").strip()
    if not to_vid.startswith("npc_"):
        return rep
    pid = str(rep.get("attacker_id") or "").strip()
    if not pid:
        return rep

    wd = Path(workdir)
    rid = str(rep.get("event_id") or (to_vid + ":" + str(rep.get("tick") or 0)))
    stats_p = wd / "player_stats.json"
    stats = _read_json(stats_p, {"schema": "player_stats_v0", "players": {}})
    pm = stats.get("players") if isinstance(stats.get("players"), dict) else {}
    if not isinstance(pm, dict):
        pm = {}
    rec = pm.get(pid) if isinstance(pm.get(pid), dict) else {}
    applied = rec.get("first_blood_applied") if isinstance(rec.get("first_blood_applied"), dict) else {}
    if rid in applied or int(rec.get("npc_tier1_wins") or 0) > 1:
        rep["first_blood"] = applied.get(rid) or rec.get("first_blood_last")
        return rep
    if int(rec.get("npc_tier1_wins") or 0) != 1:
        return rep

    tick = int(rep.get("tick") or rep.get("resolve_tick") or 0)
    spec = build_first_blood_reward(pid, to_vid, tick)

    # Grant resources to player's village.
    vdoc = _read_json(wd / "villages.json", {"villages": {}})
    vmap = vdoc.get("villages") if isinstance(vdoc, dict) else {}
    if isinstance(vmap, dict):
        for vid, v in vmap.items():
            if not isinstance(v, dict) or str(v.get("owner_id") or "") != pid:
                continue
            res = v.get("resources") if isinstance(v.get("resources"), dict) else {}
            for k, amt in (spec.get("resources") or {}).items():
                res[str(k)] = int(res.get(k) or 0) + int(amt or 0)
            v["resources"] = res
            vmap[vid] = v
            break
        vdoc["villages"] = vmap
        _write_json_atomic(wd / "villages.json", vdoc)

    # Hero XP (if hero exists) or stash pending XP on player stats.
    heroes_p = wd / "heroes.json"
    heroes = _read_json(heroes_p, {"schema": "heroes_v1", "items": []})
    items = heroes.get("items") if isinstance(heroes.get("items"), list) else []
    hero_found = False
    for it in items:
        if not isinstance(it, dict) or str(it.get("owner_id") or "") != pid:
            continue
        it["xp"] = int(it.get("xp") or 0) + int(spec.get("hero_xp") or 0)
        it["level"] = max(1, 1 + int(it["xp"]) // 100)
        hero_found = True
        break
    if hero_found:
        heroes["items"] = items
        _write_json_atomic(heroes_p, heroes)
    else:
        rec["pending_hero_xp"] = int(rec.get("pending_hero_xp") or 0) + int(spec.get("hero_xp") or 0)

    applied[rid] = {"reward_id": spec.get("reward_id"), "tick": tick}
    rec["first_blood_applied"] = applied
    rec["first_blood_last"] = spec
    pm[pid] = rec
    stats["players"] = pm
    _write_json_atomic(stats_p, stats)

    rep["first_blood"] = spec
    return rep
