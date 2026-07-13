"""Target deck (v648): a server-built, ranked list of "what to attack/scout next".

The player should not have to guess where to click on a blank map. Given the visible candidates
(NPC camps / rival villages) plus which tiles the player has scouted, this emits stable target cards
— each with risk, recommended troops, possible reward, and the EXACT action payload (raid or scout).

Pure + deterministic. Fog-of-war + safety invariants:
  - never reveal exact defender values for an UNSCOUTED candidate (delegated to scout_intel_v1)
  - if the target is not scouted, the recommended action is SCOUT (not raid)
  - never recommend a raid when the player has no units
  - stable ordering: (kind bias, risk rank, distance, id)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

from game.mvp.scout_intel_v1 import build_scout_intel, _defender_strength

_RISK_RANK = {"low": 0, "medium": 1, "none": 2, "unknown": 3, "high": 4}
# NPC/rival targets outrank empty expansion tiles so first-hour flow scouts the camp, not random land.
_KIND_BIAS = {"npc_camp": 0, "rival_village": 1}

_DECISION_BY_RISK = {"low": "safe", "medium": "greedy", "high": "bossy", "unknown": "unknown", "none": "resource_rich"}

# First-conflict naming: a threat with a name is a reason to fight, not a debug row.
# Deterministic per target id (no RNG); paired lists keep the combinations varied.
_THREAT_ADJ = ("Ashen", "Ironfang", "Blackmoor", "Vulture", "Grimwater", "Redclaw", "Duskwind", "Saltrock")
_THREAT_NOUN = ("Raiders", "Bandits", "Marauders", "Warband", "Outlaws", "Reavers")


def threat_name_for(target_id: str, kind: str) -> str:
    """Deterministic human name for an NPC threat (same id -> same name)."""
    if str(kind) != "npc_camp":
        return ""
    h = 0
    for ch in str(target_id):
        h = (h * 31 + ord(ch)) % 100003
    adj = _THREAT_ADJ[h % len(_THREAT_ADJ)]
    noun = _THREAT_NOUN[(h // len(_THREAT_ADJ)) % len(_THREAT_NOUN)]
    return f"{adj} {noun}"


def _reward_preview(intel: Dict[str, Any], *, scouted: bool, kind: str) -> Dict[str, Any]:
    loot = intel.get("possible_loot") if isinstance(intel.get("possible_loot"), dict) else {}
    resources = {k: int(loot.get(k) or 0) for k in ("wood", "clay", "iron", "food") if int(loot.get(k) or 0) > 0}
    preview: Dict[str, Any] = {"resources": resources}
    if scouted and kind == "npc_camp":
        preview["extras"] = ["first_loot_chance", "shard_hint"]
    elif scouted:
        preview["extras"] = ["raid_loot"]
    else:
        preview["extras"] = ["unknown_until_scout"]
    return preview


def _fun_metadata(intel: Dict[str, Any], *, kind: str, risk: str, scouted: bool, label: str,
                   identity_name: str = "") -> Dict[str, Any]:
    flavor = intel.get("target_flavor") if isinstance(intel.get("target_flavor"), dict) else {}
    # A real identity (NPC threat name or a player's own village name) always
    # outranks scout_intel's generic risk-flavor title ("Rival village") —
    # that title is about the SCOUTING HOOK, not who the target actually is.
    title = str(identity_name or flavor.get("title") or label)
    decision = "unknown" if not scouted else _DECISION_BY_RISK.get(str(risk), "unknown")
    fun_rank = "first_blood" if (scouted and kind == "npc_camp" and risk == "low") else (
        "risky_loot" if risk in ("medium", "high") else (
            "safe_loot" if risk == "low" else "scout_first"))
    risk_txt = {"low": "low losses", "medium": "medium risk", "high": "high losses",
                "unknown": "unknown risk", "none": "no combat"}.get(str(risk), "unknown risk")
    loot = intel.get("possible_loot") if isinstance(intel.get("possible_loot"), dict) else {}
    loot_parts = [f"{v} {k}" for k, v in sorted(loot.items()) if int(v or 0) > 0][:3]
    reward_txt = ", ".join(loot_parts) if loot_parts else (
        "revealed by scout" if not scouted else "raid loot")
    if scouted and kind == "npc_camp":
        reward_txt += ", chance of first loot"
    headline = title if scouted else f"{title} · scout first"
    return {
        "fun_rank": fun_rank,
        "reward_preview": _reward_preview(intel, scouted=scouted, kind=kind),
        "decision_type": decision,
        "headline": headline,
        "stakes": {"risk_text": risk_txt, "reward_text": reward_txt},
        "target_flavor": flavor,
        "poi_category": {"safe": "Safe loot", "greedy": "Risky loot", "bossy": "Risky loot",
                           "unknown": "Unknown target", "resource_rich": "Resource field"}.get(decision, "Target"),
    }


def _dist(a: Optional[Tuple[int, int]], b: Tuple[int, int]) -> int:
    if not a:
        return 9999
    return abs(int(a[0]) - int(b[0])) + abs(int(a[1]) - int(b[1]))


def build_target_deck(
    *,
    candidates: List[Dict[str, Any]],
    player_militia: int,
    scouted_xy: Set[str],
    home_xy: Optional[Tuple[int, int]] = None,
    limit: int = 6,
) -> List[Dict[str, Any]]:
    pm = max(0, int(player_militia or 0))
    out: List[Dict[str, Any]] = []
    for c in candidates or []:
        if not isinstance(c, dict):
            continue
        x, y = c.get("x"), c.get("y")
        if x is None or y is None:
            continue
        key = f"{int(x)},{int(y)}"
        scouted = key in (scouted_xy or set())
        kind = str(c.get("kind") or ("npc_camp" if str(c.get("owner_id") or "").startswith("npc") else "rival_village"))
        defender = {"troops": c.get("troops")} if (scouted and isinstance(c.get("troops"), dict)) else None
        intel = build_scout_intel(
            tile={"x": x, "y": y, "occupied_by": c.get("id") or c.get("owner_id") or kind,
                  "terrain_type": c.get("terrain_type"), "resources": c.get("resources") or {}},
            scouted=scouted, defender=defender, player_militia=pm,
        )
        risk = str(intel.get("risk") or "unknown")
        rec_mil = int((intel.get("recommended_troops") or {}).get("militia") or 0)
        def_strength = 0
        if scouted and isinstance(defender, dict):
            dt = defender.get("troops") if isinstance(defender.get("troops"), dict) else {}
            def_strength = _defender_strength(dt)

        # Decide the action under the safety/fog invariants. action_reason tells the
        # UI the HONEST why (an already-scouted camp must not say "scout to reveal").
        militia_needed = 0
        if not scouted:
            action = {"api": "/api/game/quick/scout", "payload": {"x": x, "y": y}}
            action_kind = "scout"
            action_reason = "unscouted"
        elif pm <= 0 or risk == "unknown":
            action = {"api": "/api/game/quick/scout", "payload": {"x": x, "y": y}}
            action_kind = "scout"
            action_reason = "no_troops" if pm <= 0 else "unscouted"
        elif def_strength > 0 and pm < rec_mil:
            # Below the intel's OWN recommended force -- re-scout/train, don't
            # send a raid the system's own math doesn't actually endorse.
            # First-30-min friction fix (owner-approved 2026-07-13): the old
            # gate only checked risk=="high" (a coarser, separate threshold),
            # so a "medium risk" matchup (attacker force ~= raw defender
            # strength) could read "ready" here while recommended_troops
            # already knew it wasn't enough -- a live playtest hit exactly
            # this and lost. Gate must agree with the number it recommends.
            action = {"api": "/api/game/quick/scout", "payload": {"x": x, "y": y}}
            action_kind = "scout"
            action_reason = "outmatched"
            militia_needed = max(1, int(rec_mil))
        else:
            action = {"api": "/api/game/quick/raid", "payload": {"x": x, "y": y, "militia": max(1, min(rec_mil or 1, pm))}}
            action_kind = "raid"
            action_reason = "ready"

        dist = _dist((int(x), int(y)), home_xy) if home_xy else 9999
        travel_ticks = max(1, int(dist))

        tid = f"{kind}_{int(x)}_{int(y)}"
        tname = threat_name_for(tid, kind)
        # Real players get their own chosen/generated village name (set at
        # FOUND_VILLAGE) instead of a generic "Rival village" for everyone —
        # the same identity-over-category-label principle NPC camps already
        # got from threat_name_for.
        rival_name = str(c.get("name") or "").strip() if kind != "npc_camp" else ""
        default_label = ("Weak NPC camp" if (kind == "npc_camp" and risk == "low") else
                          ("NPC camp" if kind == "npc_camp" else "Rival village"))
        label = rival_name or default_label
        out.append({
            "id": tid,
            "kind": kind,
            "label": label,
            "threat_name": tname,
            "tile": {"x": x, "y": y},
            "risk": risk,
            "risk_band": risk,
            "travel_ticks": travel_ticks,
            "loot_estimate": intel.get("possible_loot") or {},
            "recommended_action": action_kind,
            "recommended_troops": intel.get("recommended_troops") or {},
            "possible_reward": intel.get("possible_loot") or {},
            "known": scouted,
            "action_kind": action_kind,
            "action_reason": action_reason,
            "militia_needed": int(militia_needed),
            # Squad preview: honest defender estimate (tier + units only when scouted;
            # scout_intel enforces the fog invariant, we just pass it through).
            "defense_estimate": dict(intel.get("defense_estimate") or {}),
            "action": action,
            **_fun_metadata(intel, kind=kind, risk=risk, scouted=scouted,
                            label=(tname or label), identity_name=(tname or rival_name)),
        })

    out.sort(key=lambda t: (
        0 if (t.get("known") and str(t.get("action_kind") or "") == "raid") else (1 if t.get("known") else 2),
        _KIND_BIAS.get(str(t.get("kind") or ""), 2),
        _RISK_RANK.get(str(t["risk"]), 5),
        _dist((t["tile"]["x"], t["tile"]["y"]), home_xy) if home_xy else 0,
        str(t["id"]),
    ))
    return out[: max(1, int(limit))]
