from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Tuple

from game.mvp.travel_time import build_stack_unit_counts


class RaidError(ValueError):
    """Deterministic raid resolver errors."""


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise RaidError("raid_json_read_failed") from e


def _load_units_db(repo_root: Path) -> Dict[str, Any]:
    units_path = repo_root / "game" / "content" / "units" / "units_v1.json"
    if not units_path.exists():
        raise RaidError("units_data_missing")
    doc = _read_json(units_path)
    if not isinstance(doc, dict):
        raise RaidError("units_doc_not_object")
    units = doc.get("units")
    if not isinstance(units, dict):
        raise RaidError("units_missing_units")
    return units


def _load_counters(repo_root: Path) -> Dict[str, Any]:
    p = repo_root / "game" / "content" / "units" / "counters_v1.json"
    if not p.exists():
        return {}
    doc = _read_json(p)
    if not isinstance(doc, dict):
        return {}
    return doc


def _tags_for_units(units_db: Dict[str, Any], unit_counts: Dict[str, int]) -> Dict[str, bool]:
    tags: Dict[str, bool] = {}
    for unit_id in sorted(unit_counts.keys()):
        c = unit_counts.get(unit_id)
        if not isinstance(unit_id, str) or not isinstance(c, int) or int(c) <= 0:
            continue
        u = units_db.get(unit_id)
        if not isinstance(u, dict):
            continue
        t = u.get("tags")
        if isinstance(t, list):
            for x in t:
                if isinstance(x, str) and x:
                    tags[str(x)] = True
    return tags


def _raid_coeff_bp_for_unit(units_db: Dict[str, Any], unit_id: str) -> int:
    u = units_db.get(unit_id)
    if not isinstance(u, dict):
        raise RaidError(f"unit_not_found:{unit_id}")
    t = u.get("tags")
    tags = set([str(x) for x in t]) if isinstance(t, list) else set()
    if "raider" in tags:
        return 12000
    if "slow" in tags:
        return 9000
    return 10000


def _unit_power(units_db: Dict[str, Any], unit_id: str) -> int:
    u = units_db.get(unit_id)
    if not isinstance(u, dict):
        raise RaidError(f"unit_not_found:{unit_id}")
    bs = u.get("base_stats_milli")
    if not isinstance(bs, dict):
        raise RaidError(f"unit_base_stats_missing:{unit_id}")
    p = bs.get("power")
    if not isinstance(p, int):
        raise RaidError(f"unit_power_not_int:{unit_id}")
    if int(p) <= 0:
        raise RaidError(f"unit_power_nonpositive:{unit_id}")
    return int(p)


def _unit_defense(units_db: Dict[str, Any], unit_id: str) -> int:
    u = units_db.get(unit_id)
    if not isinstance(u, dict):
        raise RaidError(f"unit_not_found:{unit_id}")
    bs = u.get("base_stats_milli")
    if not isinstance(bs, dict):
        raise RaidError(f"unit_base_stats_missing:{unit_id}")
    d = bs.get("defense")
    if not isinstance(d, int):
        raise RaidError(f"unit_defense_not_int:{unit_id}")
    if int(d) <= 0:
        raise RaidError(f"unit_defense_nonpositive:{unit_id}")
    return int(d)


def _safe_int(v: Any) -> int:
    try:
        return int(v or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return 0


def _resolve_raid_io(
    *,
    workdir: str,
    attacker_vid: str,
    defender_vid: str,
    attacker_id: str,
    unit_counts: Dict[str, int],
    tick: int,
    travel_ticks: int,
    travel_ticks_base: int,
    travel_ticks_after_scout: int,
    travel_ticks_speed: int,
    sink_bp: int,
    sink_mult_bp: int,
    loot_eff_bonus_bp: int,
    loot_per_power: int,
) -> Dict[str, Any]:
    """Deterministic raid resolver.

    This module is intentionally simple and integer-only.
    """
    repo_root = Path(__file__).resolve().parents[2]
    units_db = _load_units_db(repo_root)
    counters_doc = _load_counters(repo_root)

    wd = Path(str(workdir))
    villages_path = wd / "villages.json"
    if not villages_path.exists():
        raise RaidError("villages_missing")
    villages = _read_json(villages_path)
    vmap = villages.get("villages") if isinstance(villages, dict) else None
    if not isinstance(vmap, dict):
        raise RaidError("villages_not_object")
    if attacker_vid not in vmap:
        raise RaidError("attacker_village_missing")
    if defender_vid not in vmap:
        raise RaidError("defender_village_missing")

    vsrc = vmap[attacker_vid]
    vdst = vmap[defender_vid]
    if not isinstance(vsrc, dict) or not isinstance(vdst, dict):
        raise RaidError("village_not_object")

    # Defender resources snapshot
    res_d = vdst.get("resources") if isinstance(vdst.get("resources"), dict) else {}
    if not isinstance(res_d, dict):
        res_d = {}

    # Defender troops + building defense
    troops_d = vdst.get("troops") if isinstance(vdst.get("troops"), dict) else {}
    if not isinstance(troops_d, dict):
        troops_d = {}

    militia_gear_d = vdst.get("militia_gear") if isinstance(vdst.get("militia_gear"), dict) else {}
    if not isinstance(militia_gear_d, dict):
        militia_gear_d = {}

    # Normalize legacy troop keys (militia/archer/scout) to canonical unit ids.
    troops_d_units = build_stack_unit_counts(troops=troops_d, militia_gear=militia_gear_d)

    defense_power_milli = 0
    for unit_id in sorted(troops_d_units.keys()):
        c = troops_d_units.get(unit_id)
        if not isinstance(unit_id, str) or not isinstance(c, int) or int(c) <= 0:
            continue
        defense_power_milli += int(_unit_defense(units_db, unit_id)) * int(c)

    b = vdst.get("buildings") if isinstance(vdst.get("buildings"), dict) else {}
    if not isinstance(b, dict):
        b = {}
    wall_lvl = _safe_int(b.get("wall"))
    tower_lvl = _safe_int(b.get("tower"))
    fort_lvl = _safe_int(b.get("fort"))
    if wall_lvl < 0 or tower_lvl < 0 or fort_lvl < 0:
        raise RaidError("building_level_negative")
    defense_power_milli += int(wall_lvl) * 250
    defense_power_milli += int(tower_lvl) * 300
    defense_power_milli += int(fort_lvl) * 400

    # Raid power
    raid_power_milli = 0
    for unit_id in sorted(unit_counts.keys()):
        c = unit_counts.get(unit_id)
        if not isinstance(unit_id, str) or not isinstance(c, int) or int(c) <= 0:
            continue
        coeff_bp = _raid_coeff_bp_for_unit(units_db, unit_id)
        pow_i = _unit_power(units_db, unit_id)
        raid_power_milli += int(c) * int(pow_i) * int(coeff_bp) // 10000

    success = bool(int(raid_power_milli) > int(defense_power_milli))

    # Loot efficiency
    loot_eff_bp = 10000
    atk_tags = _tags_for_units(units_db, unit_counts)
    def_tags = _tags_for_units(units_db, {k: _safe_int(troops_d_units.get(k)) for k in sorted(troops_d_units.keys())})

    # Counters-driven loot bonus: raider vs slow
    bonus_bp = 0
    try:
        ctrs = counters_doc.get("counters") if isinstance(counters_doc, dict) else None
        if isinstance(ctrs, list):
            for row in ctrs:
                if not isinstance(row, dict):
                    continue
                if str(row.get("attacker_tag") or "") == "raider" and str(row.get("defender_tag") or "") == "slow":
                    bonus_bp = _safe_int(row.get("loot_eff_bp"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        bonus_bp = 0

    if atk_tags.get("raider") and def_tags.get("slow"):
        loot_eff_bp = int(loot_eff_bp) + int(bonus_bp)

    # World-event bonus (deterministic; provided by adapter).
    if int(loot_eff_bonus_bp) != 0:
        loot_eff_bp = int(loot_eff_bp) + int(loot_eff_bonus_bp)

    # Determine loot total cap
    total_available = sum(_safe_int(res_d.get(k)) for k in ("wood", "clay", "iron", "food"))
    if total_available < 0:
        raise RaidError("resources_negative")

    raid_scale = int(raid_power_milli) // 1000
    loot_cap = min(int(total_available), int(raid_scale) * int(loot_per_power))
    loot_total = 0
    sunk_total = 0
    loot_map: Dict[str, int] = {}
    sunk_map: Dict[str, int] = {}

    if success and loot_cap > 0:
        # Apply efficiency
        loot_take_total = int(loot_cap) * int(loot_eff_bp) // 10000
        if loot_take_total < 0:
            loot_take_total = 0
        remaining = int(loot_take_total)
        for res in ("wood", "clay", "iron", "food"):
            if remaining <= 0:
                break
            avail = _safe_int(res_d.get(res))
            if avail <= 0:
                continue
            take = avail if avail < remaining else remaining
            if take <= 0:
                continue
            # World-event sink multiplier (deterministic; provided by adapter).
            eff_sink_bp = int(sink_bp)
            if int(sink_mult_bp) != 10000:
                eff_sink_bp = int(eff_sink_bp) * int(sink_mult_bp) // 10000
            if eff_sink_bp < 0:
                eff_sink_bp = 0
            sunk = int(take) * int(eff_sink_bp) // 10000
            if sunk < 0:
                sunk = 0
            gain = int(take) - int(sunk)
            res_d[res] = int(avail) - int(take)
            vsrc.setdefault("resources", {})
            if not isinstance(vsrc.get("resources"), dict):
                vsrc["resources"] = {}
            vsrc["resources"][res] = _safe_int(vsrc["resources"].get(res)) + int(gain)
            loot_map[res] = int(loot_map.get(res, 0) or 0) + int(take)
            sunk_map[res] = int(sunk_map.get(res, 0) or 0) + int(sunk)
            loot_total += int(take)
            sunk_total += int(sunk)
            remaining -= int(take)

        vdst.setdefault("resources", {})
        vdst["resources"] = {k: _safe_int(res_d.get(k)) for k in ("wood", "clay", "iron", "food")}

    # Losses model on fail
    losses: Dict[str, int] = {}
    if not success:
        diff = int(defense_power_milli) - int(raid_power_milli)
        if diff < 0:
            diff = 0
        # loss_bp is capped, deterministic
        loss_bp = min(8000, 1000 + (diff // 50))
        for unit_id in sorted(unit_counts.keys()):
            c = unit_counts.get(unit_id)
            if not isinstance(unit_id, str) or not isinstance(c, int) or int(c) <= 0:
                continue
            lose = int(c) * int(loss_bp) // 10000
            if lose <= 0:
                continue
            losses[unit_id] = int(lose)

    report = {
        "schema": "raid_report_v0",
        "tick": int(tick),
        "attacker_id": str(attacker_id),
        "attacker_village_id": str(attacker_vid),
        "defender_village_id": str(defender_vid),
        "travel_ticks": int(travel_ticks),
        "travel_ticks_base": int(travel_ticks_base),
        "travel_ticks_after_scout": int(travel_ticks_after_scout),
        "travel_ticks_speed": int(travel_ticks_speed),
        "raid_power": int(raid_power_milli),
        "defense_power": int(defense_power_milli),
        "success": bool(success),
        "loot": {k: int(loot_map.get(k, 0) or 0) for k in ("wood", "clay", "iron", "food")},
        "sunk": {k: int(sunk_map.get(k, 0) or 0) for k in ("wood", "clay", "iron", "food")},
        "losses": {k: int(losses.get(k, 0) or 0) for k in sorted(losses.keys())},
        "loot_eff_bp": int(loot_eff_bp),
        "sink_bp": int(sink_bp),
        "sink_mult_bp": int(sink_mult_bp),
        "loot_eff_bonus_bp": int(loot_eff_bonus_bp),
    }

    # Persist updated villages.json
    _write_json(villages_path, villages)

    return {
        "ok": True,
        "success": bool(success),
        "loot_total": int(loot_total),
        "sunk_total": int(sunk_total),
        "loot": report["loot"],
        "sunk": report["sunk"],
        "losses": report["losses"],
        "report": report,
    }


def _write_json(path: Path, obj: Dict[str, Any]) -> None:
    try:
        s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise RaidError("raid_json_dump_failed") from e
    path.write_text(s + "\n", encoding="utf-8")


def resolve_raid(*, world: Dict[str, Any], players: Dict[str, Any], villages: Dict[str, Any], ev: Dict[str, Any], reports_dir: Path) -> Dict[str, Any]:
    """Tick-runner adapter for RAID_RESOLVE events.

    Implementation uses workdir file sync for consistency with other subsystems.
    """
    payload = ev.get("payload") or {}
    if not isinstance(payload, dict):
        raise RaidError("raid_payload_not_object")
    attacker_vid = str(payload.get("from") or "")
    defender_vid = str(payload.get("to") or "")
    attacker_id = str(payload.get("attacker_id") or "")
    if not attacker_vid or not defender_vid or not attacker_id:
        raise RaidError("raid_missing_fields")
    troops = payload.get("troops") if isinstance(payload.get("troops"), dict) else {}
    unit_counts: Dict[str, int] = {}
    for k in sorted(troops.keys()):
        v = troops.get(k)
        if isinstance(k, str) and isinstance(v, int) and int(v) > 0:
            unit_counts[str(k)] = int(v)
    wd = reports_dir.parent
    villages_path = wd / "villages.json"
    # Sync in-memory villages to disk for IO-based resolver
    _write_json(villages_path, villages)
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    sink_bp = int(params.get("raid_sink_bp", 500) or 500)
    loot_per_power = int(params.get("raid_loot_per_power", 1) or 1)
    execute_tick = int(ev.get("execute_tick") or int(world.get("tick") or 0) or 0)

    # Optional deterministic world-event modifiers.
    sink_mult_bp = 10000
    loot_eff_bonus_bp = 0
    try:
        from game.mvp.world_events_v1 import raid_loot_eff_bonus_bp as _loot_bonus_bp
        from game.mvp.world_events_v1 import raid_sink_mult_bp as _sink_mult_bp

        sink_mult_bp = int(_sink_mult_bp(world, tick=int(execute_tick)))
        loot_eff_bonus_bp = int(_loot_bonus_bp(world, tick=int(execute_tick)))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        sink_mult_bp = 10000
        loot_eff_bonus_bp = 0
    r = _resolve_raid_io(
        workdir=str(wd),
        attacker_vid=attacker_vid,
        defender_vid=defender_vid,
        attacker_id=attacker_id,
        unit_counts=unit_counts,
        tick=int(execute_tick),
        travel_ticks=int(payload.get("travel_ticks") or 0),
        travel_ticks_base=int(payload.get("travel_ticks_base") or 0),
        travel_ticks_after_scout=int(payload.get("travel_ticks_after_scout") or 0),
        travel_ticks_speed=int(payload.get("travel_ticks_speed") or 0),
        sink_bp=int(sink_bp),
        sink_mult_bp=int(sink_mult_bp),
        loot_eff_bonus_bp=int(loot_eff_bonus_bp),
        loot_per_power=int(loot_per_power),
    )
    # Reload villages back into memory
    v2 = _read_json(villages_path)
    if isinstance(v2, dict):
        villages.clear()
        villages.update(v2)

    # Resolve defender_id deterministically from villages.json (post-raid state).
    defender_id = ""
    try:
        vmap2 = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
        vdst2 = vmap2.get(str(defender_vid)) if isinstance(vmap2, dict) else None
        if isinstance(vdst2, dict):
            defender_id = str(vdst2.get("owner_id") or "")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        defender_id = ""

    # War objective hook (baseline-safe): record raid into active raid_tribute war, if any.
    war_id: str = ""
    war_goal: str = ""
    try:
        wars_path = reports_dir.parent / "wars.json"
        if wars_path.exists() and defender_id:
            from game.mvp.wars import apply_war_record_raid

            wars_doc = _read_json(wars_path)
            wres = apply_war_record_raid(
                wars_doc,
                tick=int(execute_tick),
                attacker_id=str(attacker_id),
                defender_id=str(defender_id),
                success=bool(r.get("success")),
                loot_total=int(r.get("loot_total") or 0),
            )
            if bool(wres.ok):
                war_id = str(wres.war_id or "")
                war_goal = "raid_tribute" if war_id else ""
                _write_json(wars_path, wres.wars)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
        war_id = ""
        war_goal = ""
    # Write report
    reports_dir.mkdir(parents=True, exist_ok=True)
    fname = f"raid_{ev.get('id')}.json"
    rep = r.get("report") if isinstance(r.get("report"), dict) else {}
    rep2 = dict(rep)
    rep2["event_id"] = ev.get("id")
    rep2["attacker_id"] = attacker_id
    if war_id:
        rep2["war_id"] = str(war_id)
    if war_goal:
        rep2["war_goal"] = str(war_goal)
    # First winning loop closure (owner-approved 2026-07-13): grant +5
    # commander XP to the attacker on a successful player-initiated raid.
    # Mirror of npc_loop's grant for NPC-initiated combat; idempotent by
    # event_id so the same event_id in RAID_RESOLVED never double-grants.
    try:
        from game.mvp.raid_win_hero_xp_v1 import apply_raid_win_hero_xp_from_raid_report
        rep2 = apply_raid_win_hero_xp_from_raid_report(str(wd), rep2)
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as _e:
        # XP grant is cosmetic on top of the raid report; corruption here must
        # not fail the raid resolution itself. Log so the drop is auditable.
        print("[OPS_WARN] raid_win_hero_xp_grant_failed:", str(_e))
    # First-win loot floor (owner-approved 2026-07-13): mints resources
    # exactly-once per player. Module owns idempotency by event_id AND per-
    # player applied flag; shared with the BATTLE_RESOLVE path via
    # player_stats.first_win_bounty.
    try:
        from game.mvp.first_win_loot_floor_v1 import apply_first_win_loot_floor_from_raid_report
        rep2 = apply_first_win_loot_floor_from_raid_report(str(wd), rep2, villages=villages)
        # raids.py's outer flow is disk-driven (_resolve_raid_io wrote
        # villages.json; we synced it back into memory at line ~397). My
        # applier mutated the in-memory dict -- persist to disk now so the
        # topup survives regardless of the outer tick's write policy.
        if isinstance(rep2.get("first_win_bounty"), dict) and rep2["first_win_bounty"].get("topup"):
            _write_json(villages_path, villages)
    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as _e:
        print("[OPS_WARN] first_win_loot_floor_grant_failed:", str(_e))
    _write_json(reports_dir / fname, rep2)
    # World stats (create keys only when used)
    st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
    if not isinstance(st, dict):
        st = {}
    st["raids_total"] = int(st.get("raids_total") or 0) + 1
    if bool(r.get("success")):
        st["raid_success_total"] = int(st.get("raid_success_total") or 0) + 1

    # Per-player raid SSOT (baseline-safe): only materializes when raids happen.
    pp = st.get("per_player") if isinstance(st.get("per_player"), dict) else {}
    if not isinstance(pp, dict):
        pp = {}
    akey = str(attacker_id)
    dkey = str(defender_id)
    aps = pp.get(akey) if isinstance(pp.get(akey), dict) else {}
    dps = pp.get(dkey) if isinstance(pp.get(dkey), dict) else {}
    if not isinstance(aps, dict):
        aps = {}
    if not isinstance(dps, dict):
        dps = {}

    aps["raids_sent_total"] = int(aps.get("raids_sent_total") or 0) + 1
    if bool(r.get("success")):
        aps["raids_sent_success_total"] = int(aps.get("raids_sent_success_total") or 0) + 1
    else:
        aps["raids_sent_fail_total"] = int(aps.get("raids_sent_fail_total") or 0) + 1

    if dkey:
        dps["raids_received_total"] = int(dps.get("raids_received_total") or 0) + 1
        if bool(r.get("success")):
            dps["raids_received_success_total"] = int(dps.get("raids_received_success_total") or 0) + 1
        else:
            dps["raids_received_fail_total"] = int(dps.get("raids_received_fail_total") or 0) + 1

    loot_total_i = int(r.get("loot_total") or 0)
    sunk_total_i = int(r.get("sunk_total") or 0)
    if loot_total_i > 0:
        aps["raid_loot_taken_total"] = int(aps.get("raid_loot_taken_total") or 0) + int(loot_total_i)
        if dkey:
            dps["raid_loot_lost_total"] = int(dps.get("raid_loot_lost_total") or 0) + int(loot_total_i)
    if sunk_total_i > 0:
        aps["raid_loot_sunk_total"] = int(aps.get("raid_loot_sunk_total") or 0) + int(sunk_total_i)

    # Deterministic re-attach
    pp[akey] = {k: int(aps.get(k) or 0) for k in sorted(aps.keys())}
    if dkey:
        pp[dkey] = {k: int(dps.get(k) or 0) for k in sorted(dps.keys())}
    st["per_player"] = {k: pp[k] for k in sorted(pp.keys())}
    loot = r.get("loot") if isinstance(r.get("loot"), dict) else {}
    sunk = r.get("sunk") if isinstance(r.get("sunk"), dict) else {}
    loot_total_map = st.get("raid_loot_total") if isinstance(st.get("raid_loot_total"), dict) else {}
    if not isinstance(loot_total_map, dict):
        loot_total_map = {}
    sunk_total_map = st.get("raid_loot_sunk_total") if isinstance(st.get("raid_loot_sunk_total"), dict) else {}
    if not isinstance(sunk_total_map, dict):
        sunk_total_map = {}
    for k in ("wood","clay","iron","food"):
        lv = int(loot.get(k) or 0)
        sv = int(sunk.get(k) or 0)
        if lv > 0:
            loot_total_map[k] = int(loot_total_map.get(k) or 0) + lv
        if sv > 0:
            sunk_total_map[k] = int(sunk_total_map.get(k) or 0) + sv
    if loot_total_map:
        st["raid_loot_total"] = {kk: int(loot_total_map.get(kk) or 0) for kk in sorted(loot_total_map.keys())}
    if sunk_total_map:
        st["raid_loot_sunk_total"] = {kk: int(sunk_total_map.get(kk) or 0) for kk in sorted(sunk_total_map.keys())}
    if int(r.get("sunk_total") or 0) > 0:
        st["sink_total"] = int(st.get("sink_total") or 0) + int(r.get("sunk_total") or 0)
    if int(r.get("loot_total") or 0) > 0:
        st["raid_net"] = int(st.get("raid_net") or 0) + int(r.get("loot_total") or 0)
    losses = r.get("losses") if isinstance(r.get("losses"), dict) else {}
    if losses:
        ul = st.get("unit_losses_total") if isinstance(st.get("unit_losses_total"), dict) else {}
        if not isinstance(ul, dict):
            ul = {}
        for uk in sorted(losses.keys()):
            lv = int(losses.get(uk) or 0)
            if lv > 0:
                ul[str(uk)] = int(ul.get(str(uk)) or 0) + lv
        st["unit_losses_total"] = {kk: int(ul.get(kk) or 0) for kk in sorted(ul.keys())}
        # Population depth interlock: a raid's casualties WOUND your village workforce.
        # Wounded villagers cost production until they heal (regen each tick), so combat
        # losses hurt your economy — raiding is a real risk, not free. villager_pool is
        # self-contained (own safe IO); no battle-math change.
        try:
            from game.mvp.villager_pool import apply_unit_losses as _apply_vill_losses
            _apply_vill_losses(
                str(reports_dir.parent),
                str(attacker_vid),
                {str(uk): int(losses.get(uk) or 0) for uk in losses},
                int(execute_tick),
            )
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as _e:
            raise RaidError("raid_villager_losses_failed") from _e
    world["stats"] = st
    return rep2
