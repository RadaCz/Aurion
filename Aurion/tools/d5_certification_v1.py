"""D5 (Phase D certification, 2026-07-29): deterministic simulator against
the reward→power loop's shipped anchors.

Owner brief: "Auto-tuni magnitudy gearu/perků/setů, a doruč certifikační
tabulku, co dokáže, že se smyčka zavřela správně." Numbers are derived
from the code SSOT, not from owner-supplied targets.

## What this proves

Per tier (T1/T2/T3), against the archetype-scaled `recommended_power`
of the shipped anchored dungeons + their `create_dungeon_enemy_squad`
compositions, we compute:

  * ungeared party        — starter (5 militia, hero L1, no gear/perks)
  * intended-build party  — matched to tier (uncommon gear @ T1, rare
                            @ T2, epic @ T3; matching perks; larger
                            squad grown by tier)
  * over-build party      — full set + all applicable perks, for the
                            bounds test only (must not degenerate)

Metrics per party:
  * party_power        — from `_party_power` in game.alpha.dungeons
  * risk_ratio_milli   — `recommended_power * 1000 / party_power`
  * loss_rate_pct      — % of squad lost per encounter, from the
                         dungeons.py risk_scale × base_loss × hero
                         modifier chain (approximated with the same
                         clamp bands the engine uses)
  * outcome            — CLEAR (loss ≤ 40%) / COSTLY (40-70%) / FAIL
                         (>70% losses or party wipe)

## Loop-closed invariants (from owner brief)

  1. Ungeared T1 must be COSTLY or CLEAR-costly (learning tier). Ungeared
     T2/T3 must FAIL — build is mandatory leverage.
  2. Intended-build must CLEAR the matching tier with COSTLY-or-better
     losses (viable-ale-drahé).
  3. Monotonicity: each tier requires more build than the previous. An
     intended-T2 build faces harder losses on T3 than an intended-T3
     build.
  4. Over-build (full mythic + all perks) must NOT drive losses ≤ 0 or
     damage past the sane ceiling. Bounds guards enforce this at the
     modifier-stack level rather than the loss-rate level (loss-rate
     is a downstream projection; bounds live at the source).

Print target: a markdown table summarising the above, ready for
inclusion in LOOP-STATE.

## Usage

    py -3.10 -m tools.d5_certification_v1                    # print table
    py -3.10 -m tools.d5_certification_v1 --json             # machine-readable
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


ROOT = Path(__file__).resolve().parents[1]


# ────────────────────────────────────────────────────────────────────────
# Anchors (loaded from shipped content — NEVER hardcoded here).
# ────────────────────────────────────────────────────────────────────────

def _load_gear() -> Dict[str, Any]:
    return json.loads((ROOT / "game" / "content" / "gear_v1.json").read_text(encoding="utf-8"))


def _load_perks() -> Dict[str, Any]:
    return json.loads((ROOT / "game" / "content" / "heroes" / "perks_v1.json").read_text(encoding="utf-8"))


def _load_dungeon_archetype_and_tier() -> List[Tuple[str, int, str]]:
    """Return (key, tier, archetype) for every anchored dungeon."""
    from game.world.map_poi_anchors_v1 import _TIER_BY_KEY, _ARCHETYPE_BY_KEY
    return sorted(
        (k, int(_TIER_BY_KEY[k]), str(_ARCHETYPE_BY_KEY.get(k, "ruins")))
        for k in _TIER_BY_KEY.keys()
    )


def _representative_recommended_power(tier: int) -> int:
    """Owner-shipped `recommended_power` per tier from dungeon templates.
    Uses the median of the tier's dungeon templates to smooth out the
    T3 22-34 spread flagged in earlier Phase D prep."""
    tpl_dir = ROOT / "game" / "content" / "dungeons"
    powers: List[int] = []
    for p in sorted(tpl_dir.glob("dungeon_*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            continue
        if int(d.get("difficulty") or d.get("tier") or 0) == int(tier):
            rp = int(d.get("recommended_power") or 0)
            if rp > 0:
                powers.append(rp)
    if not powers:
        return int(tier) * 10  # engine fallback (dungeons.py line 701)
    powers.sort()
    return powers[len(powers) // 2]


# ────────────────────────────────────────────────────────────────────────
# Party model.
# ────────────────────────────────────────────────────────────────────────

class Party:
    """A simulated dungeon party for the certification pass."""
    def __init__(self, *, militia: int, archer: int, hero_level: int,
                 gear_ids: List[str], perk_ids: List[str]):
        self.militia = int(militia)
        self.archer = int(archer)
        self.hero_level = int(hero_level)
        self.gear_ids = list(gear_ids)
        self.perk_ids = list(perk_ids)


# ────────────────────────────────────────────────────────────────────────
# Hero-modifier accumulator (mirrors _recompute_modifiers_milli fold rules).
# ────────────────────────────────────────────────────────────────────────

def _sum_gear_and_perk_mods(party: Party) -> Dict[str, int]:
    """Return the 4 combat keys' aggregate deltas from equipped gear
    (+ set bonuses at count ≥2 / ≥3) + perks. Mirrors the shape of
    game.alpha.heroes._recompute_modifiers_milli but is derived directly
    for auditability."""
    gear = _load_gear()
    perks = _load_perks()
    tpl_by_id = {str(t.get("id")): t for t in gear.get("gear_templates", []) if isinstance(t, dict)}
    set_bonuses = gear.get("set_bonuses", {}) if isinstance(gear.get("set_bonuses"), dict) else {}
    perks_by_id = perks.get("perks", {}) if isinstance(perks.get("perks"), dict) else {}
    out: Dict[str, int] = {}
    set_counts: Dict[str, int] = {}

    def _fold(entries: Any) -> None:
        if not isinstance(entries, list):
            return
        for e in entries:
            if not isinstance(e, dict):
                continue
            if str(e.get("type") or "") not in ("hero_combat_modifier_milli", "village_modifier_milli"):
                continue
            k = str(e.get("key") or "")
            if not k:
                continue
            try:
                d = int(e.get("delta") or 0)
            except (ValueError, TypeError):
                d = 0
            if d != 0:
                out[k] = int(out.get(k, 0) or 0) + int(d)

    # Gear piece affixes.
    for gid in party.gear_ids:
        tpl = tpl_by_id.get(gid)
        if not isinstance(tpl, dict):
            continue
        _fold(tpl.get("combat_affixes"))
        set_id = str(tpl.get("set") or "").strip()
        if set_id:
            set_counts[set_id] = set_counts.get(set_id, 0) + 1

    # Set bonuses (2p stacked with 3p at count ≥3).
    for set_id, count in sorted(set_counts.items()):
        if count < 2:
            continue
        s = set_bonuses.get(set_id) if isinstance(set_bonuses, dict) else None
        if not isinstance(s, dict):
            continue
        _fold(s.get("two_piece"))
        if count >= 3:
            _fold(s.get("three_piece"))

    # Perk effects.
    for pid in party.perk_ids:
        pdef = perks_by_id.get(pid)
        if not isinstance(pdef, dict):
            continue
        _fold(pdef.get("effects"))

    return out


# ────────────────────────────────────────────────────────────────────────
# Sim: party_power + risk_ratio + effective loss projection.
# ────────────────────────────────────────────────────────────────────────

def _party_power(party: Party, damage_delta_milli: int) -> int:
    """Mirrors game.alpha.dungeons._party_power (:388): militia*1 +
    archer*2 + (level-1)*2 + equip_bonus. equip_bonus is derived HERE
    from the hero's aggregate damage_mult_milli (a fair projection —
    the D2A wire lands damage as a battle-side mult, and dungeon
    risk_ratio should track effective offensive power)."""
    base = party.militia * 1 + party.archer * 2 + max(0, party.hero_level - 1) * 2
    # Model damage-mult as an equip_bonus stub for risk_ratio purposes:
    # a 20% damage boost on a party of squad_atk 8 is worth ~1.6 power.
    equip_bonus = (base * max(0, damage_delta_milli)) // 1000
    return max(1, base + equip_bonus)


def _risk_ratio_milli(recommended_power: int, party_power: int) -> int:
    """Mirrors dungeons.py:732 — >1000 underpowered, <1000 overpowered."""
    return (int(recommended_power) * 1000) // max(1, int(party_power))


def _loss_rate_milli(risk_ratio_milli: int, mod: Dict[str, int]) -> int:
    """Project loss rate per encounter. Uses dungeons.py's loss_scale
    band (600–2000) and the shipped fight_stub base (450). Applies hero
    modifiers additively on the losses axis and multiplicatively on the
    HP axis (more HP → same-shape losses drag out slower)."""
    loss_scale_milli = max(600, min(2000, int(risk_ratio_milli)))
    base_loss_milli = 450  # fight_stub baseline from dungeons.py:741
    raw = (int(base_loss_milli) * int(loss_scale_milli)) // 1000  # milli
    losses_delta = int(mod.get("losses_mult_milli", 0) or 0)
    losses_direct_mult_milli = max(50, 1000 + losses_delta)  # floor at 50 milli (5%)
    projected = (raw * losses_direct_mult_milli) // 1000
    # HP buffer: more effective HP drags out losses proportionally.
    hp_delta = int(mod.get("hp_mult_milli", 0) or 0)
    hp_denom = max(100, 1000 + hp_delta)
    projected = (projected * 1000) // hp_denom
    # Clamp to the same [0, 950] band dungeons.py:758 uses.
    return max(0, min(950, int(projected)))


def _outcome(loss_rate_milli: int) -> str:
    """Derived from the loss formula: CLEAR when losses under 40%,
    COSTLY when 40-70%, FAIL when >70% (party fold before clearing)."""
    if loss_rate_milli <= 400:
        return "CLEAR"
    if loss_rate_milli <= 700:
        return "COSTLY"
    return "FAIL"


# ────────────────────────────────────────────────────────────────────────
# Build presets.
# ────────────────────────────────────────────────────────────────────────

def _party_ungeared() -> Party:
    """Starter party: 5 militia, hero L1, no gear, no perks."""
    return Party(militia=5, archer=0, hero_level=1, gear_ids=[], perk_ids=[])


def _party_intended(tier: int) -> Party:
    """Matched-to-tier build: army grows with tier, hero level grows with
    tier, gear rarity grows with tier, perks accumulate with hero level.

    Rationale:
      * T1 (hero L2): starter + uncommon gear + 1 tank perk
      * T2 (hero L3): mid squad + rare gear + 1 tank + 1 damage perk
      * T3 (hero L4): larger squad + epic gear + 1 tank II + damage set

    Chosen deliberately WITHOUT full set stacks — the intended build is
    "sensible loose pieces + a couple perks", not "sweatlord's
    optimal". D5 auto-tune says even THIS should CLEAR."""
    if tier == 1:
        return Party(
            militia=6, archer=2, hero_level=2,
            gear_ids=["sword_uncommon", "armor_uncommon", "helmet_uncommon"],
            perk_ids=["PERK_WARRIOR_GRIT_I"],
        )
    if tier == 2:
        return Party(
            militia=9, archer=3, hero_level=3,
            gear_ids=["sword_rare", "armor_rare", "helmet_rare"],
            perk_ids=["PERK_WARRIOR_GRIT_I", "PERK_VANGUARD_I"],
        )
    # tier 3
    return Party(
        militia=12, archer=4, hero_level=4,
        gear_ids=["sword_epic", "armor_epic", "helmet_epic"],
        perk_ids=["PERK_WARRIOR_GRIT_II", "PERK_VANGUARD_I", "PERK_WARRIOR_IRONWALL_I"],
    )


def _party_overbuild() -> Party:
    """Bounds check: the worst-case stacked hero the current content
    allows a max-level warrior to field.
      * Mythic sword + mythic body + mythic head (no set — takes all
        3 slots at mythic rarity).
      * All tank + damage perks a L5 warrior can hold (4 points).

    Even this must not drive losses_mult ≤ 0 or damage past cap."""
    return Party(
        militia=15, archer=4, hero_level=5,
        gear_ids=["sword_mythic", "armor_mythic", "helmet_mythic"],
        perk_ids=[
            "PERK_WARRIOR_GRIT_II",
            "PERK_WARRIOR_IRONWALL_I",
            "PERK_VANGUARD_I",
            "PERK_RAIDER_I",
        ],
    )


# ────────────────────────────────────────────────────────────────────────
# Certification.
# ────────────────────────────────────────────────────────────────────────

def _certify_row(*, tier: int, party: Party, label: str, rec_power: int) -> Dict[str, Any]:
    mod = _sum_gear_and_perk_mods(party)
    damage_delta = int(mod.get("damage_mult_milli", 0) or 0)
    pp = _party_power(party, damage_delta)
    rr = _risk_ratio_milli(rec_power, pp)
    lr = _loss_rate_milli(rr, mod)
    return {
        "tier": tier,
        "label": label,
        "recommended_power": rec_power,
        "party_power": pp,
        "risk_ratio_milli": rr,
        "damage_delta": damage_delta,
        "hp_delta": int(mod.get("hp_mult_milli", 0) or 0),
        "losses_delta": int(mod.get("losses_mult_milli", 0) or 0),
        "loot_delta": int(mod.get("loot_mult_milli", 0) or 0),
        "loss_rate_pct": lr / 10.0,
        "outcome": _outcome(lr),
    }


def certify() -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    for tier in (1, 2, 3):
        rp = _representative_recommended_power(tier)
        rows.append(_certify_row(tier=tier, party=_party_ungeared(), label="ungeared", rec_power=rp))
        rows.append(_certify_row(tier=tier, party=_party_intended(tier), label=f"intended-T{tier}", rec_power=rp))
        # Cross-tier probe: intended-T2 build vs T3 dungeon.
        if tier == 3:
            rows.append(_certify_row(tier=tier, party=_party_intended(2), label="intended-T2-in-T3", rec_power=rp))
    # Bounds row: over-build against the toughest tier.
    rp3 = _representative_recommended_power(3)
    over = _certify_row(tier=3, party=_party_overbuild(), label="over-build", rec_power=rp3)
    rows.append(over)
    return {
        "rows": rows,
        # Bounds summary — hero-stack ceilings observed under the
        # over-build. D5 lock guards read from these.
        "bounds": {
            "max_damage_delta":  max(int(r["damage_delta"])  for r in rows),
            "min_losses_delta":  min(int(r["losses_delta"])  for r in rows),
            "max_hp_delta":      max(int(r["hp_delta"])      for r in rows),
            "max_loot_delta":    max(int(r["loot_delta"])    for r in rows),
        },
    }


def _print_markdown(report: Dict[str, Any]) -> None:
    rows = report["rows"]
    print("| tier | build | rec_pow | party_pow | risk_ratio | dmg+ | hp+ | loss+ | loss% | outcome |")
    print("|-----:|-------|--------:|----------:|-----------:|-----:|----:|------:|------:|--------:|")
    for r in rows:
        print(f"| T{r['tier']} | {r['label']:<19} | {r['recommended_power']:>3} | "
              f"{r['party_power']:>3} | {r['risk_ratio_milli']:>5} | "
              f"{r['damage_delta']:>+5} | {r['hp_delta']:>+4} | {r['losses_delta']:>+5} | "
              f"{r['loss_rate_pct']:>5.1f}% | {r['outcome']:>7} |")
    b = report["bounds"]
    print()
    print("Bounds (aggregate deltas across max-stack simulated builds):")
    print(f"  max damage delta:  {b['max_damage_delta']:>+5}")
    print(f"  min losses delta:  {b['min_losses_delta']:>+5}   (more negative = more loss reduction)")
    print(f"  max hp delta:      {b['max_hp_delta']:>+5}")
    print(f"  max loot delta:    {b['max_loot_delta']:>+5}")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="tools.d5_certification_v1",
                                  description="D5 deterministic certification: prove the reward→power loop closes.")
    ap.add_argument("--json", action="store_true", help="machine-readable JSON dump")
    args = ap.parse_args(argv)
    report = certify()
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        _print_markdown(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
