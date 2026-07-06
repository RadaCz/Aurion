from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

def _load_ux_config(workdir: str) -> Dict[str, Any]:
    p = Path(workdir) / "ux_config.json"
    if not p.exists():
        return {}
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("UX_CONFIG_READ_FAILED") from e
    return obj if isinstance(obj, dict) else {}


def _ux_enabled(workdir: str) -> bool:
    cfg = _load_ux_config(workdir)
    if not isinstance(cfg, dict):
        return False
    schema = str(cfg.get("schema") or "")
    if schema and schema != "ux_config_v1":
        return False
    enable = cfg.get("enable")
    if not isinstance(enable, dict):
        return False
    return bool(enable.get("onboarding_objectives", False))

def ux_enabled(workdir: str) -> bool:
    """Return True if UX onboarding/objectives are enabled for this workdir.


    Gate is workdir-local to avoid changing golden baseline semantics by default.
    """
    wd = Path(workdir)
    cfg_p = wd / "ux_config.json"
    if not cfg_p.exists():
        return False
    obj = _read_json(cfg_p) if cfg_p.exists() else {}
    if not isinstance(obj, dict):
        return False
    enable = obj.get("enable") if isinstance(obj.get("enable"), dict) else {}
    if not isinstance(enable, dict):
        return False
    return bool(enable.get("onboarding_objectives", False))


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("UX_READ_JSON_FAILED") from e
    return obj if isinstance(obj, dict) else {}


def _load_onboarding(repo_root: Path) -> Dict[str, Any]:
    p = repo_root / "game" / "content" / "ux" / "onboarding_v1.json"
    obj = _read_json(p) if p.exists() else {}
    if not isinstance(obj, dict) or obj.get("schema") != "onboarding_v1":
        return {"schema": "onboarding_v1", "steps": []}
    obj.setdefault("steps", [])
    return obj


def _load_objectives(repo_root: Path) -> Dict[str, Any]:
    p = repo_root / "game" / "content" / "ux" / "objectives_v1.json"
    obj = _read_json(p) if p.exists() else {}
    if not isinstance(obj, dict) or obj.get("schema") != "objectives_v1":
        return {"schema": "objectives_v1", "daily": [], "weekly": []}
    obj.setdefault("daily", [])
    obj.setdefault("weekly", [])
    return obj


def record_starvation_seen(players: Dict[str, Any], player_id: str, tick: int) -> None:
    pmap = players.get("players")
    if not isinstance(pmap, dict):
        return
    p = pmap.get(str(player_id))
    if not isinstance(p, dict):
        return
    flags = p.get("ux_flags")
    if not isinstance(flags, dict):
        flags = {}
        p["ux_flags"] = flags
    if not bool(flags.get("starvation_seen", False)):
        flags["starvation_seen"] = True
        flags["starvation_seen_tick"] = int(tick)


def _require_step_met(step: Dict[str, Any], pid: str, players: Dict[str, Any], villages: Dict[str, Any], world_stats: Dict[str, Any]) -> bool:
    req = step.get("requires")
    if not isinstance(req, dict):
        return True

    vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
    owned: List[tuple[str, Dict[str, Any]]] = []
    for vid, vv in (vmap or {}).items():
        if isinstance(vv, dict) and str(vv.get("owner_id") or "") == pid:
            owned.append((str(vid), vv))
    owned = sorted(owned, key=lambda t: t[0])

    if "building" in req:
        need = req.get("building")
        if not isinstance(need, dict) or not owned:
            return False
        b = owned[0][1].get("buildings")
        if not isinstance(b, dict):
            return False
        for k, v in sorted(need.items(), key=lambda kv: str(kv[0])):
            try:
                lvl = int(b.get(str(k), 0) or 0)
            except (ValueError, TypeError):
                lvl = 0
            try:
                need_lvl = int(v or 0)
            except (ValueError, TypeError):
                need_lvl = 0
            if lvl < need_lvl:
                return False

    if "troops" in req:
        need = req.get("troops")
        if not isinstance(need, dict) or not owned:
            return False
        t = owned[0][1].get("troops")
        if not isinstance(t, dict):
            return False
        for k, v in sorted(need.items(), key=lambda kv: str(kv[0])):
            try:
                cnt = int(t.get(str(k), 0) or 0)
            except (ValueError, TypeError):
                cnt = 0
            try:
                need_cnt = int(v or 0)
            except (ValueError, TypeError):
                need_cnt = 0
            if cnt < need_cnt:
                return False

    if "stats" in req:
        need = req.get("stats")
        if not isinstance(need, dict):
            return False
        per = world_stats.get("per_player") if isinstance(world_stats.get("per_player"), dict) else {}
        pdata = per.get(pid) if isinstance(per, dict) else None
        pdata = pdata if isinstance(pdata, dict) else {}
        for k, v in sorted(need.items(), key=lambda kv: str(kv[0])):
            try:
                cur = int(pdata.get(str(k), 0) or 0)
            except (ValueError, TypeError):
                cur = 0
            try:
                needv = int(v or 0)
            except (ValueError, TypeError):
                needv = 0
            if cur < needv:
                return False

    if "flags" in req:
        need = req.get("flags")
        if not isinstance(need, dict):
            return False
        pmap = players.get("players")
        pdoc = pmap.get(pid) if isinstance(pmap, dict) else None
        flags = pdoc.get("ux_flags") if isinstance(pdoc, dict) else {}
        flags = flags if isinstance(flags, dict) else {}
        for k, v in sorted(need.items(), key=lambda kv: str(kv[0])):
            if bool(flags.get(str(k), False)) != bool(v):
                return False

    return True


def apply_ux_tick(workdir: str, world: Dict[str, Any], players: Dict[str, Any], villages: Dict[str, Any]) -> None:
    if not _ux_enabled(workdir):
        return

    repo_root = Path(__file__).resolve().parents[2]
    tick = int(world.get("tick", 0) or 0)

    stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
    if not isinstance(stats, dict):
        stats = {}
        world["stats"] = stats

    per_player = stats.get("per_player")
    if not isinstance(per_player, dict):
        per_player = {}
        stats["per_player"] = per_player

    onboarding = _load_onboarding(repo_root)
    objectives = _load_objectives(repo_root)

    pmap = players.get("players")
    if not isinstance(pmap, dict):
        return

    day_len = int((world.get("params") or {}).get("day_length_ticks", 100) or 100)
    week_len = int((world.get("params") or {}).get("week_length_ticks", 700) or 700)
    if day_len <= 0:
        day_len = 100
    if week_len <= 0:
        week_len = 700
    day_idx = int(tick // day_len)
    week_idx = int(tick // week_len)

    for pid, pdoc in sorted(pmap.items(), key=lambda kv: kv[0]):
        if not isinstance(pdoc, dict):
            continue
        pid_s = str(pid)
        pdoc.setdefault("id", pid_s)

        pp = per_player.get(pid_s)
        if not isinstance(pp, dict):
            pp = {}
            per_player[pid_s] = pp

        ux = pdoc.get("ux")
        if not isinstance(ux, dict):
            ux = {}
            pdoc["ux"] = ux

        # onboarding
        ob = ux.get("onboarding")
        if not isinstance(ob, dict):
            ob = {"schema": "onboarding_progress_v1", "step_index": 0, "completed": False}
            ux["onboarding"] = ob

        if not bool(ob.get("completed", False)):
            steps = onboarding.get("steps") if isinstance(onboarding.get("steps"), list) else []
            idx = int(ob.get("step_index", 0) or 0)
            while idx < len(steps):
                st = steps[idx] if isinstance(steps[idx], dict) else {}
                if st.get("type") == "complete":
                    ob["completed"] = True
                    idx += 1
                    break
                if _require_step_met(st, pid_s, players, villages, stats):
                    idx += 1
                    continue
                break
            ob["step_index"] = int(idx)

        # objectives state
        obj_state = ux.get("objectives")
        if not isinstance(obj_state, dict):
            obj_state = {"schema": "objectives_state_v1", "daily": {}, "weekly": {}, "day_idx": day_idx, "week_idx": week_idx}
            ux["objectives"] = obj_state

        if int(obj_state.get("day_idx", day_idx)) != int(day_idx):
            obj_state["daily"] = {}
            obj_state["day_idx"] = int(day_idx)
        if int(obj_state.get("week_idx", week_idx)) != int(week_idx):
            obj_state["weekly"] = {}
            obj_state["week_idx"] = int(week_idx)

        def _metric_value(metric: str) -> int:
            if metric == "dominance_points_gained":
                base_key = f"dominance_base_week_{week_idx}"
                base = int(obj_state.get(base_key, 0) or 0)
                dmap = stats.get("dominance_points_by_player") if isinstance(stats.get("dominance_points_by_player"), dict) else {}
                cur = int(dmap.get(pid_s, 0) or 0) if isinstance(dmap, dict) else 0
                if base_key not in obj_state:
                    obj_state[base_key] = int(cur)
                    base = int(cur)
                return max(0, int(cur) - int(base))
            return int(pp.get(metric, 0) or 0)

        daily = objectives.get("daily") if isinstance(objectives.get("daily"), list) else []
        for item in daily:
            if not isinstance(item, dict):
                continue
            oid = str(item.get("id") or "")
            metric = str(item.get("metric") or "")
            try:
                target = int(item.get("target") or 0)
            except (ValueError, TypeError):
                target = 0
            if not oid or not metric or target <= 0:
                continue
            st = obj_state["daily"].get(oid) if isinstance(obj_state.get("daily"), dict) else None
            if not isinstance(st, dict):
                st = {"target": int(target), "done": False, "progress": 0}
                obj_state["daily"][oid] = st
            cur = _metric_value(metric)
            st["progress"] = int(min(int(cur), int(target)))
            st["done"] = bool(int(cur) >= int(target))

        weekly = objectives.get("weekly") if isinstance(objectives.get("weekly"), list) else []
        for item in weekly:
            if not isinstance(item, dict):
                continue
            oid = str(item.get("id") or "")
            metric = str(item.get("metric") or "")
            try:
                target = int(item.get("target") or 0)
            except (ValueError, TypeError):
                target = 0
            if not oid or not metric or target <= 0:
                continue
            st = obj_state["weekly"].get(oid) if isinstance(obj_state.get("weekly"), dict) else None
            if not isinstance(st, dict):
                st = {"target": int(target), "done": False, "progress": 0}
                obj_state["weekly"][oid] = st
            cur = _metric_value(metric)
            st["progress"] = int(min(int(cur), int(target)))
            st["done"] = bool(int(cur) >= int(target))
