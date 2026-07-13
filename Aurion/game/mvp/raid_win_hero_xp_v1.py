"""Flat commander XP on every raid win (owner-approved, 2026-07-12).

The frontend already promises this: army.js's heroProgressHintHtml() shows
"win a raid to earn commander XP" only while hero.xp is falsy, switching to
the XP-progress hint the moment hero.xp > 0. This module is the entire
backend half of that promise -- no new UI, no new config surface.

Deliberately NOT feature-flag-gated: first_blood_reward_v1 already covers
the "big one-time bonus" case; this is the small always-on per-win drip.
Pure builder + idempotent applier keyed by battle report id, mirroring
first_blood_reward_v1's pattern so both can coexist without colliding
(separate tracking dict, separate heroes.json write is naturally additive).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps

RAID_WIN_HERO_XP = 5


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


def apply_raid_win_hero_xp_if_needed(workdir: str, rep: Dict[str, Any]) -> Dict[str, Any]:
    """Grant RAID_WIN_HERO_XP to the attacker's commander, exactly once per
    battle report id. No-op for non-wins and non-battle reports."""
    if not isinstance(rep, dict) or rep.get("schema") != "battle_report_v1":
        return rep
    if str(rep.get("winner") or "") != "ATTACKER":
        return rep
    pid = str(rep.get("attacker_id") or "").strip()
    if not pid:
        return rep

    wd = Path(workdir)
    to_vid = str(rep.get("to") or "").strip()
    tick = int(rep.get("tick") or rep.get("resolve_tick") or 0)
    rid = str(rep.get("event_id") or (to_vid + ":" + str(tick)))

    stats_p = wd / "player_stats.json"
    stats = _read_json(stats_p, {"schema": "player_stats_v0", "players": {}})
    pm = stats.get("players") if isinstance(stats.get("players"), dict) else {}
    if not isinstance(pm, dict):
        pm = {}
    rec = pm.get(pid) if isinstance(pm.get(pid), dict) else {}
    applied = rec.get("raid_win_xp_applied") if isinstance(rec.get("raid_win_xp_applied"), dict) else {}

    if rid in applied:
        rep["hero_xp_gain"] = RAID_WIN_HERO_XP
        return rep

    heroes_p = wd / "heroes.json"
    heroes = _read_json(heroes_p, {"schema": "heroes_v1", "items": []})
    items = heroes.get("items") if isinstance(heroes.get("items"), list) else []
    hero_found = False
    for it in items:
        if not isinstance(it, dict) or str(it.get("owner_id") or "") != pid:
            continue
        it["xp"] = int(it.get("xp") or 0) + RAID_WIN_HERO_XP
        it["level"] = max(1, 1 + int(it["xp"]) // 100)
        hero_found = True
        break
    if hero_found:
        heroes["items"] = items
        _write_json_atomic(heroes_p, heroes)
    else:
        rec["pending_hero_xp"] = int(rec.get("pending_hero_xp") or 0) + RAID_WIN_HERO_XP

    applied[rid] = {"tick": tick}
    rec["raid_win_xp_applied"] = applied
    pm[pid] = rec
    stats["players"] = pm
    _write_json_atomic(stats_p, stats)

    rep["hero_xp_gain"] = RAID_WIN_HERO_XP
    return rep


def apply_raid_win_hero_xp_from_raid_report(workdir: str, rep: Dict[str, Any]) -> Dict[str, Any]:
    """Sibling of apply_raid_win_hero_xp_if_needed that speaks raid_report_v0
    (game/mvp/raids.py's schema, used by player-initiated /quick/raid), not
    battle_report_v1 (npc_loop's schema). Same idempotent-by-report-id
    pattern, same +5 XP grant.

    Wired from raids.resolve_raid so a player raid win produces the same
    hero_xp_gain surface a NPC-initiated combat already does.
    """
    if not isinstance(rep, dict) or rep.get("schema") != "raid_report_v0":
        return rep
    if not bool(rep.get("success")):
        return rep
    pid = str(rep.get("attacker_id") or "").strip()
    if not pid:
        return rep

    # Adapt to the battle_report_v1-shaped helper's inputs. "to" and
    # "winner" are the only two fields that shape differs on -- everything
    # else (event_id, tick, attacker_id) already matches.
    shim = dict(rep)
    shim["schema"] = "battle_report_v1"
    shim["winner"] = "ATTACKER"
    shim["to"] = str(rep.get("defender_village_id") or "")
    shim = apply_raid_win_hero_xp_if_needed(workdir, shim)
    if "hero_xp_gain" in shim:
        rep["hero_xp_gain"] = int(shim["hero_xp_gain"])
    return rep
