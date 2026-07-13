"""First-win loot floor (owner-approved 2026-07-13): a player's first-ever
raid win gets a guaranteed minimum loot payout so it reads as a real
reward -- not "1 clay, 1 iron, 1 wood" for a first triumph.

Anchor: FIRST_WIN_LOOT_FLOOR = 120 per resource is roughly one early
building's cost, so the message a first-time player reads is "my first
raid paid for the next upgrade." Feel knob -- change the constant to
retune without touching logic. Deliberately NOT RNG.

MINTS RESOURCES -> exactly-once semantics are mandatory. Idempotency
by report event_id AND by per-player applied flag (first_win_bounty
on player_stats). A replay of the same event MUST NOT double-credit;
a second, DIFFERENT raid win from the same player MUST NOT trigger a
second floor either -- both are covered.

Wired from both player-initiated combat paths (mirrors
raid_win_hero_xp_v1.py's dual-wiring exactly):
- tick_runner._resolve_battle (BATTLE_RESOLVE, battle_report_v1) --
  what /api/game/quick/raid actually fires with a tactic pick.
- raids.resolve_raid (RAID_RESOLVE, raid_report_v0) -- the shadow
  raid-audit path.

Guarded against NPC-initiated attacks (retaliation): a real player
DEFENDING must never see the bounty applied. attacker_id must be a
real player id (no "npc" prefix) and winner must be ATTACKER.

Deliberately NOT flag-gated: the whole point is that the FIRST win
always feels like a reward. first_blood_reward_v1's flag gate is for
the *bigger* one-off bonus; this is the always-on floor beneath it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps

FIRST_WIN_LOOT_FLOOR = 120
FIRST_WIN_LOOT_RESOURCES = ("clay", "food", "iron", "wood")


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


def _reflect_prior_bounty_on_report(rep: Dict[str, Any], prior: Dict[str, Any]) -> None:
    """Same-event replay: mirror the prior topup back onto the returned
    report (loot fields + first_win_bounty marker) WITHOUT re-crediting
    any resources on disk. Idempotency contract for feed/replay reads.
    """
    topup = prior.get("topup") if isinstance(prior.get("topup"), dict) else {}
    floor = int(prior.get("floor") or FIRST_WIN_LOOT_FLOOR)
    if topup:
        loot = rep.get("loot") if isinstance(rep.get("loot"), dict) else {}
        if not isinstance(loot, dict):
            loot = {}
        for k in FIRST_WIN_LOOT_RESOURCES:
            cur = int(loot.get(k) or 0)
            loot[str(k)] = max(cur, floor)
        rep["loot"] = loot
    rep["first_win_bounty"] = {"topup": dict(topup), "floor": floor}


def apply_first_win_loot_floor_if_needed(
    workdir: str,
    rep: Dict[str, Any],
    villages: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Grant a first-win loot floor to the attacker exactly once (per
    player, across sessions/villages). No-op for losses, NPC attackers,
    replays, or subsequent wins.

    When `villages` is provided (the in-memory {"villages": {...}} dict
    the caller holds), the topup mutates that dict in place -- required
    when running inside tick_runner._resolve_battle, which persists
    villages atomically at end-of-tick and would otherwise clobber a
    mid-tick disk write. When `villages` is None, the applier falls back
    to reading and writing villages.json directly (used by unit tests
    and by any caller that only has workdir).
    """
    if not isinstance(rep, dict) or rep.get("schema") != "battle_report_v1":
        return rep
    if str(rep.get("winner") or "") != "ATTACKER":
        return rep
    pid = str(rep.get("attacker_id") or "").strip()
    if not pid or pid.startswith("npc"):
        return rep

    wd = Path(workdir)
    tick = int(rep.get("tick") or rep.get("resolve_tick") or 0)
    to_vid = str(rep.get("to") or "").strip()
    rid = str(rep.get("event_id") or (to_vid + ":" + str(tick)))

    stats_p = wd / "player_stats.json"
    stats = _read_json(stats_p, {"schema": "player_stats_v0", "players": {}})
    pm = stats.get("players") if isinstance(stats.get("players"), dict) else {}
    if not isinstance(pm, dict):
        pm = {}
    rec = pm.get(pid) if isinstance(pm.get(pid), dict) else {}
    if not isinstance(rec, dict):
        rec = {}

    prior = rec.get("first_win_bounty") if isinstance(rec.get("first_win_bounty"), dict) else None
    if prior is not None:
        # Already applied at least once for this player. If the incoming
        # report IS the same event (replay/re-resolve), reflect the same
        # topup back on the report -- but do NOT re-credit resources on
        # disk. Otherwise (a genuine subsequent win), no floor: subsequent
        # raids stand on their own natural loot.
        if str(prior.get("applied_event_id") or "") == rid:
            _reflect_prior_bounty_on_report(rep, prior)
        return rep

    # Compute the topup vs the current loot on the report.
    loot = rep.get("loot") if isinstance(rep.get("loot"), dict) else {}
    if not isinstance(loot, dict):
        loot = {}
    topup: Dict[str, int] = {}
    new_loot: Dict[str, int] = {}
    for k in FIRST_WIN_LOOT_RESOURCES:
        cur = int(loot.get(k) or 0)
        add = FIRST_WIN_LOOT_FLOOR - cur
        if add > 0:
            topup[str(k)] = int(add)
        new_loot[str(k)] = max(cur, FIRST_WIN_LOOT_FLOOR)

    # Credit the topup to the attacker's village. Prefer the "from" village
    # (the one that launched the attack); fall back to the first owned
    # village -- matches first_blood_reward_v1's fallback pattern.
    from_vid = str(rep.get("from") or "").strip()
    if topup:
        # In-memory path (tick_runner._resolve_battle): mutate the shared
        # villages dict. Disk path (standalone/tests): read/write villages.json.
        in_memory = villages is not None
        if in_memory:
            vdoc = villages
        else:
            vdoc = _read_json(wd / "villages.json", {"schema": "villages_v0", "villages": {}})
        vmap = vdoc.get("villages") if isinstance(vdoc, dict) else {}
        if not isinstance(vmap, dict):
            vmap = {}
        target_vid: Optional[str] = None
        v_by_from = vmap.get(from_vid) if from_vid else None
        if isinstance(v_by_from, dict) and str(v_by_from.get("owner_id") or "") == pid:
            target_vid = from_vid
        else:
            for vid in sorted(vmap.keys()):
                v = vmap.get(vid)
                if isinstance(v, dict) and str(v.get("owner_id") or "") == pid:
                    target_vid = vid
                    break
        if target_vid:
            v = vmap.get(target_vid)
            if isinstance(v, dict):
                res = v.get("resources") if isinstance(v.get("resources"), dict) else {}
                if not isinstance(res, dict):
                    res = {}
                for k, add in topup.items():
                    res[str(k)] = int(res.get(k) or 0) + int(add)
                v["resources"] = res
                vmap[target_vid] = v
                if in_memory:
                    # Ensure the dict is left in a consistent shape but do
                    # NOT write to disk -- caller persists at end-of-tick.
                    vdoc["villages"] = vmap
                else:
                    vdoc["villages"] = vmap
                    _write_json_atomic(wd / "villages.json", vdoc)

    # Rewrite report loot to reflect the floored totals (so the feed reads
    # honestly), and stamp a bounty marker so the UI can surface it.
    if topup:
        rep["loot"] = new_loot
    rep["first_win_bounty"] = {"topup": dict(topup), "floor": FIRST_WIN_LOOT_FLOOR}

    # Persist the applied flag -- even when topup is empty (natural loot
    # already at/above floor), so a subsequent win doesn't retrigger it.
    rec["first_win_bounty"] = {
        "applied_event_id": rid,
        "topup": dict(topup),
        "floor": FIRST_WIN_LOOT_FLOOR,
        "tick": int(tick),
    }
    pm[pid] = rec
    stats["players"] = pm
    _write_json_atomic(stats_p, stats)

    return rep


def apply_first_win_loot_floor_from_raid_report(
    workdir: str,
    rep: Dict[str, Any],
    villages: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Sibling of apply_first_win_loot_floor_if_needed that speaks
    raid_report_v0 (raids.py's schema, used by RAID_RESOLVE), not
    battle_report_v1 (tick_runner._resolve_battle's schema). Same
    exactly-once semantics -- shims into the battle_report_v1 helper
    so both paths share one applied-flag record on player_stats.

    `villages` param behaves the same way as on the sibling: pass the
    in-memory dict from resolve_raid to avoid the disk-write race.
    """
    if not isinstance(rep, dict) or rep.get("schema") != "raid_report_v0":
        return rep
    if not bool(rep.get("success")):
        return rep
    pid = str(rep.get("attacker_id") or "").strip()
    if not pid or pid.startswith("npc"):
        return rep

    shim = dict(rep)
    shim["schema"] = "battle_report_v1"
    shim["winner"] = "ATTACKER"
    shim["to"] = str(rep.get("defender_village_id") or "")
    shim["from"] = str(rep.get("attacker_village_id") or "")
    shim = apply_first_win_loot_floor_if_needed(workdir, shim, villages=villages)
    if "first_win_bounty" in shim:
        rep["first_win_bounty"] = shim["first_win_bounty"]
        if isinstance(shim.get("loot"), dict):
            rep["loot"] = shim["loot"]
    return rep
