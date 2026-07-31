"""Scout intel (v647): turn a scouted tile into a strategic decision, not just "you looked at it".

Pure + deterministic. Produces target_type / terrain / resources_hint / defense_estimate / risk /
recommended_troops / possible_loot / recommended_action from what is KNOWN about a tile.

Fog-of-war invariants (enforced here, at the projection boundary):
  - An UNSCOUTED tile must NEVER leak exact defender values — defender data is ignored unless scouted.
  - If there is no defense data, risk is "unknown" (we do not invent numbers).
  - recommended_troops + risk are deterministic functions of the inputs (no random, no wall-clock).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional


_UNIT_TAG_CACHE: Dict[str, List[str]] | None = None


def _load_unit_tags_map() -> Dict[str, List[str]]:
    """Load {unit_id: [tags]} once. Cached at module scope for reads."""
    global _UNIT_TAG_CACHE
    if _UNIT_TAG_CACHE is not None:
        return _UNIT_TAG_CACHE
    p = Path(__file__).resolve().parents[2] / "game" / "content" / "units" / "units_v1.json"
    out: Dict[str, List[str]] = {}
    try:
        catalog = json.loads(p.read_text(encoding="utf-8"))
        for uid, cfg in (catalog.get("units") or {}).items():
            if isinstance(cfg, dict):
                out[str(uid)] = [str(t) for t in (cfg.get("tags") or [])]
    except (OSError, ValueError, TypeError) as _load_err:
        # Fail-closed to empty tag map — scout_intel then reports no counter
        # hint rather than crashing the fill-and-cache path.
        _ = _load_err
    _UNIT_TAG_CACHE = out
    return out


def _enemy_archetype_from_troops(troops: Dict[str, Any],
                                 tags_map: Dict[str, List[str]]) -> Dict[str, Any]:
    """Sum unit counts by dominant tag family. Return the archetype the
    player should recognize + the counter tag that hurts it most.

    Deterministic: sort keys, break ties by tag priority order.
    """
    fam_counts: Dict[str, int] = {"infantry": 0, "ranged": 0, "cavalry": 0}
    for uid, count in sorted((troops or {}).items()):
        try:
            n = int(count or 0)
        except (TypeError, ValueError):
            n = 0
        if n <= 0:
            continue
        tags = tags_map.get(str(uid)) or []
        for fam in fam_counts:
            if fam in tags:
                fam_counts[fam] += n
                break
    total = sum(fam_counts.values())
    if total <= 0:
        return {
            "family": "unknown",
            "family_label_key": "combat.enemy.archetype.unknown",
            "counter_tag": None,
            "counter_hint_key": "combat.enemy.counter.none",
        }
    # Dominant family = max, with priority infantry > ranged > cavalry for ties.
    dominant = max(
        ("infantry", "ranged", "cavalry"),
        key=lambda f: (fam_counts[f], -("infantry ranged cavalry".index(f))),
    )
    counter_map = {
        "infantry": ("anti_infantry", "combat.enemy.counter.anti_infantry"),
        "ranged":   ("anti_ranged",   "combat.enemy.counter.anti_ranged"),
        "cavalry":  ("anti_cav",      "combat.enemy.counter.anti_cav"),
    }
    ctag, chint = counter_map[dominant]
    return {
        "family": dominant,
        "family_label_key": f"combat.enemy.archetype.{dominant}",
        "family_share_pct": int(round(100 * fam_counts[dominant] / max(1, total))),
        "counter_tag": ctag,
        "counter_hint_key": chint,
    }


def _amount_band(n: int) -> str:
    if n <= 0:
        return "none"
    if n < 10:
        return "low"
    if n < 40:
        return "medium"
    return "high"


def _loot_band_text(loot: Dict[str, Any]) -> str:
    """Fog-safe loot hint: bands only, no exact totals in flavor copy."""
    parts: List[str] = []
    for k, label in (("wood", "wood"), ("clay", "clay"), ("iron", "iron"), ("food", "food")):
        v = int(loot.get(k) or 0)
        if v <= 0:
            continue
        band = _amount_band(v)
        if band == "low":
            parts.append(f"little {label}")
        elif band == "medium":
            parts.append(label)
        else:
            parts.append(f"lots of {label}")
    return ", ".join(parts[:3]) if parts else "unknown loot"


def _loot_band_list(loot: Dict[str, Any]) -> List[Dict[str, str]]:
    """Structured, localizable loot bands (deterministic order). The client
    renders resource names + band words from i18n — no English in the params."""
    out: List[Dict[str, str]] = []
    for k in ("wood", "clay", "iron", "food"):
        v = int(loot.get(k) or 0)
        if v <= 0:
            continue
        out.append({"res": k, "band": _amount_band(v)})
        if len(out) >= 3:
            break
    return out


def _build_target_flavor(
    *,
    target_type: str,
    terrain: str,
    scouted: bool,
    risk: str,
    tier: str,
    possible_loot: Dict[str, Any],
    occupied: bool,
) -> Dict[str, str]:
    """Deterministic presentation copy for a tile/target. Never leaks unscouted defense data."""
    # Each branch carries the English copy (fallback) AND a stable i18n key +
    # structured params, so the client can render fully localized. Keys/params
    # are deterministic functions of the inputs (no random, no wall-clock).
    tt = str(target_type or "empty_tile")
    rk = str(risk or "unknown")
    trn = str(terrain or "")

    if not occupied:
        if scouted:
            return {
                "title": "Empty expansion tile",
                "hook": f"{terrain} terrain — good for scouting or claiming.",
                "payoff": "Extends your reach for the next targets.",
                "title_key": "scout.title.emptyTile",
                "hook_key": "scout.hook.emptyTile",
                "hook_params": {"terrain": trn},
            }
        return {
            "title": "Unexplored tile",
            "hook": "Send scouts first — resources or free land may be here.",
            "temptation": "Every scout reveals a new opportunity.",
            "title_key": "scout.title.unexploredTile",
            "hook_key": "scout.hook.unexploredTile",
            "hook_params": {},
        }

    if not scouted:
        if tt == "npc_camp":
            return {
                "title": "Unknown camp",
                "hook": "Something lives here — send scouts first.",
                "temptation": "First step toward a raid.",
                "title_key": "scout.title.unknownCamp",
                "hook_key": "scout.hook.unknownCamp",
                "hook_params": {},
            }
        if tt == "rival_village":
            return {
                "title": "Unknown village",
                "hook": "A foreign settlement — defense shows after scouting.",
                "temptation": "Risky, but may carry rich loot.",
                "title_key": "scout.title.unknownVillage",
                "hook_key": "scout.hook.unknownVillage",
                "hook_params": {},
            }
        return {
            "title": "Unknown target",
            "hook": "Send scouts first.",
            "temptation": "Scouting reveals what's worth it.",
            "title_key": "scout.title.unknownTarget",
            "hook_key": "scout.hook.unknownTarget",
            "hook_params": {},
        }

    loot_hint = _loot_band_text(possible_loot if isinstance(possible_loot, dict) else {})
    loot_list = _loot_band_list(possible_loot if isinstance(possible_loot, dict) else {})
    has_loot = bool(loot_list)
    if tt == "npc_camp":
        titles = {"weak": "Weak supply camp", "medium": "Fortified camp",
                  "strong": "Strong NPC garrison", "unknown": "NPC camp"}
        threats = {"weak": "light guard", "medium": "medium defense", "strong": "heavy garrison",
                   "unknown": "unknown strength"}
        tk = tier if tier in titles else "unknown"
        title = titles.get(tier, "NPC camp")
        threat = threats.get(tier, "unknown defense")
        hook = f"Has {threat}."
        if loot_hint and loot_hint != "unknown loot":
            hook += f" Scouts see {loot_hint}."
        payoff = ("Good first raid." if rk == "low"
                  else "Careful — you may lose units." if rk == "high"
                  else "Balanced target for the next wave.")
        return {
            "title": title, "hook": hook, "threat": threat, "payoff": payoff,
            "title_key": "scout.title.npcCamp_" + tk,
            "hook_key": "scout.hook.npcCampLoot" if has_loot else "scout.hook.npcCamp",
            "hook_params": {"threat": tk, "loot": loot_list},
        }

    title = "Rival village"
    hook = f"Defense estimated as {rk} risk."
    if loot_hint and loot_hint != "unknown loot":
        hook += f" Possible loot: {loot_hint}."
    return {
        "title": title,
        "hook": hook,
        "threat": f"{rk} risk",
        "temptation": "PvP raid — high reward, high risk.",
        "title_key": "scout.title.rivalVillage",
        "hook_key": "scout.hook.rivalVillageLoot" if has_loot else "scout.hook.rivalVillage",
        "hook_params": {"risk": rk, "loot": loot_list},
    }


def _defender_strength(troops: Dict[str, Any]) -> int:
    # Simple deterministic combat-weight (mirrors the militia/archer/scout upkeep ordering).
    try:
        return int(troops.get("militia") or 0) + 2 * int(troops.get("archer") or 0) + int(troops.get("scout") or 0)
    except (TypeError, ValueError):
        return 0


def build_scout_intel(*, tile: Dict[str, Any], scouted: bool, defender: Optional[Dict[str, Any]],
                      player_militia: int) -> Dict[str, Any]:
    tile = tile if isinstance(tile, dict) else {}
    x, y = tile.get("x"), tile.get("y")
    terrain = str(tile.get("terrain_type") or tile.get("type") or "unknown")
    occupied = tile.get("occupied_by")
    resources = tile.get("resources") if isinstance(tile.get("resources"), dict) else {}
    pm = max(0, int(player_militia or 0))

    if occupied:
        target_type = "npc_camp" if str(occupied).lower().startswith("npc") else "rival_village"
    elif tile.get("poi"):
        target_type = "poi"
    else:
        target_type = "empty_tile"

    resources_hint = {k: _amount_band(int(resources.get(k) or 0)) for k in ("wood", "clay", "iron", "food", "crop")
                      if k in resources}

    # FOG GATE: only consider defender data when the tile is actually scouted.
    eff_def = defender if (scouted and isinstance(defender, dict)) else None
    out: Dict[str, Any] = {
        "schema": "scout_intel_v1",
        "tile": {"x": x, "y": y},
        "target_type": target_type,
        "terrain": terrain,
        "resources_hint": resources_hint,
    }

    if not occupied:
        ploot = {k: int(resources.get(k) or 0) for k in ("wood", "clay", "iron", "food") if k in resources}
        out.update({
            "defense_estimate": {"tier": "none", "confidence": "scouted" if scouted else "unscouted"},
            "risk": "none",
            "risk_band": "none",
            "recommended_troops": {},
            "possible_loot": ploot,
            "loot_estimate": dict(ploot),
            "travel_ticks": max(1, abs(int(x or 0)) + abs(int(y or 0))) if x is not None and y is not None else 1,
            "recommended_action": "explore" if scouted else "scout",
            "target_flavor": _build_target_flavor(
                target_type=target_type, terrain=terrain, scouted=scouted, risk="none",
                tier="none", possible_loot=ploot, occupied=False),
        })
        return out

    if eff_def is None:
        # Occupied but no revealed defense -> never invent numbers.
        out.update({
            "defense_estimate": {"tier": "unknown", "confidence": "unscouted" if not scouted else "no_data"},
            "risk": "unknown",
            "risk_band": "unknown",
            "recommended_troops": {"militia": min(3, pm)} if pm > 0 else {},
            "possible_loot": {},
            "loot_estimate": {},
            "travel_ticks": max(1, abs(int(x or 0)) + abs(int(y or 0))) if x is not None and y is not None else 1,
            "recommended_action": "scout",
            "target_flavor": _build_target_flavor(
                target_type=target_type, terrain=terrain, scouted=scouted, risk="unknown",
                tier="unknown", possible_loot={}, occupied=True),
        })
        return out

    # Scouted + defense known: estimate risk + recommended army deterministically.
    troops = eff_def.get("troops") if isinstance(eff_def.get("troops"), dict) else {}
    strength = _defender_strength(troops)
    tier = "weak" if strength < 6 else ("medium" if strength < 15 else "strong")
    # Recommend ~1.5x defender strength in militia (min 1). First-30-min
    # friction fix (owner-approved 2026-07-13): this used to be clamped to
    # `pm` (the player's CURRENT militia), so it could never honestly say
    # "you need more than you have" -- a live playtest followed the game's
    # own scripted first-raid target at exactly this (clamped) recommended
    # count and lost. The number shown must be the true requirement.
    rec = max(1, int(strength * 1.5)) if strength > 0 else 1
    if pm <= 0:
        risk = "high"
    elif strength <= pm * 0.5:
        risk = "low"
    elif strength <= pm:
        risk = "medium"
    else:
        risk = "high"
    # Loot estimate must match what a won raid actually pays. The engine loots a fraction of
    # the defender's stock (world loot_percent; the played world runs 0.20 = 20%). The old 30%
    # here overpromised vs. reality — scout intel is a promise the raid has to keep.
    # NOTE (follow-up): read the world's loot_percent so the two can never drift; build_scout_intel
    # would need the world params plumbed in. Until then this tracks the played-world value.
    _LOOT_ESTIMATE_FRACTION = 0.20
    loot = {k: int(int(resources.get(k) or 0) * _LOOT_ESTIMATE_FRACTION) for k in ("wood", "clay", "iron", "food") if k in resources}
    # Phase 2 v2 (2026-07-30, owner strengthen): enemy read must
    # telegraph the COUNTER, not just counts. Dominant-tag detection
    # picks the enemy's archetype family (infantry/ranged/cavalry) and
    # exposes it as `enemy_archetype` with a counter hint the client
    # can render as "🐎 Cavalry — bring spearmen". The tag → archetype
    # → counter mapping mirrors counters_v1.json rules so if a future
    # counter rule is added the read reflects it.
    archetype = _enemy_archetype_from_troops(dict(troops), _load_unit_tags_map())
    out.update({
        "defense_estimate": {
            "tier": tier,
            "known_units": dict(troops),
            "confidence": "scouted",
            "enemy_archetype": archetype,
        },
        "risk": risk,
        "risk_band": risk,
        "recommended_troops": {"militia": rec},
        "possible_loot": loot,
        "loot_estimate": dict(loot),
        "travel_ticks": max(1, abs(int(x or 0)) + abs(int(y or 0))) if x is not None and y is not None else 1,
        # Action must agree with recommended_troops, not a separate risk-tier
        # read -- otherwise the two can (and did) disagree: risk says
        # "medium, go ahead" while the recommendation itself says "not
        # enough yet". Ties the CTA to the number actually shown.
        "recommended_action": "raid" if (pm > 0 and pm >= rec) else "train_more",
        "target_flavor": _build_target_flavor(
            target_type=target_type, terrain=terrain, scouted=True, risk=risk,
            tier=tier, possible_loot=loot, occupied=True),
    })
    return out
