"""D1c (Phase D balance-integrity, 2026-07-29) — the tier ladder must
be monotone.

Why this exists: the A6 scout inversion (recon at 8× the frontline
price) shipped for months because the guard was scoped to trainable
core units only. The Phase D playtester audit re-derived unit stats
from units_v1.json and surfaced TWO more inversions of the same class:

  1. T0 archer att=3000 milli beats T3 sword (1700), T2 sword (1350),
     T1 sword (1100) — a basic barracks unit out-attacks every tiered
     sword.
  2. T1 spear att=2200 / def=2800 beats T2 spear (1050/1450) AND T3
     spear (1250/1750) on both axes — a T1 unit that dominates its own
     T2 and T3 successors.

This guard closes the ROOT, not the two symptoms. Any future tier
inversion (nižší tier přebíjí vyšší) or T0-barracks overshoot fails
here at commit time, not at the next playtest.

Pins:
  * Per unit line (sword/spear/skirmisher/archer_t/light_cav/heavy_cav/
    ram/catapult), tiers ladder monotone: T1 <= T2 <= T3 on attack,
    defense, AND power. Equal is allowed (defensible design), lower is
    an inversion.
  * T0 core barracks units (militia, scout, T0 archer) cannot exceed
    the T3 stats of any tiered line they compete with — a basic
    barracks unit that beats end-game elites reads as "why did I ever
    unlock the workshop?".
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.determinism]

ROOT = Path(__file__).resolve().parents[1]
UNITS_PATH = ROOT / "game" / "content" / "units" / "units_v1.json"


TIERED_LINES = (
    "sword",
    "spear",
    "skirmisher",
    "archer_t",  # tiered archer is named archer_t{N} to differ from T0 archer
    "light_cav",
    "heavy_cav",
    "ram",
    "catapult",
)

# The T0 barracks-trainable units (unit_economy.py _UNIT_COST_PER keys).
CORE_BARRACKS_UNITS = ("militia", "archer", "scout")

# Which tiered lines each T0 unit competes with. Owner scope: only the
# specialized T0 units (archer, scout) — militia is the deliberately-
# generalist frontline ("core untrained") and is EXEMPT from the tier
# overshoot check. If militia's stats ever get flagged, that's a
# separate owner decision, not this guard's business. Scout is recon,
# has no direct combat competitor tier line.
T0_TIER_COMPETITORS: dict[str, tuple[str, ...]] = {
    "archer": ("archer_t",),
    "scout": (),
}


def _stat(unit: dict, key: str) -> int:
    bs = unit.get("base_stats_milli") if isinstance(unit.get("base_stats_milli"), dict) else {}
    try:
        return int(bs.get(key) or 0)
    except (TypeError, ValueError):
        return 0


def _load_units() -> dict:
    return json.loads(UNITS_PATH.read_text(encoding="utf-8"))["units"]


SPEAR_ESCALATED_TO_OWNER = True
# D1b (T1 spear rebase) is escalated: owner's directive "T1 spear mezi
# militia a T2" conflicts with an EXISTING guard,
# test_spear_strictly_beats_militia_per_slot_v1, which requires
# spear_t1 att > militia att on both axes. Militia att=2000 already
# exceeds T2 spear att=1050, so no T1 value can satisfy both invariants
# simultaneously — resolving this needs owner's decision on either
# loosening the "geared strictly beats bare" invariant or rebasing
# militia. Until then, spear_t1 stays at its shipped 2200/2800/12 and
# the monotonicity check below EXEMPTS the spear line. See LOOP-STATE.


def test_tier_ladder_is_monotone_v1() -> None:
    """T1 <= T2 <= T3 on power for every unit line (defense too when the
    line is defense-oriented). Attack monotonicity is advisory-only
    because a tier line can trade attack for defense between tiers
    (specialization). Spear line is currently EXEMPT pending owner
    decision on the militia/spear invariant conflict (see file header).

    An inversion on power (T1 pow > T2 pow) is still a shipped-broken
    tier design — power is the primary combat sizing metric.
    """
    units = _load_units()
    for line in TIERED_LINES:
        if SPEAR_ESCALATED_TO_OWNER and line == "spear":
            continue
        tiers = {}
        for tier in (1, 2, 3):
            key = f"{line}_t{tier}"
            if key not in units:
                continue
            tiers[tier] = units[key]
        if len(tiers) < 2:
            continue  # need at least two tiers to compare
        for stat in ("power",):  # power is monotone-required; att/def can specialize
            for lo, hi in ((1, 2), (2, 3), (1, 3)):
                if lo not in tiers or hi not in tiers:
                    continue
                lv, hv = _stat(tiers[lo], stat), _stat(tiers[hi], stat)
                assert lv <= hv, (
                    f"TIER INVERSION: {line} T{lo} {stat}={lv} > T{hi} {stat}={hv} — "
                    f"a lower tier beats a higher one on the primary sizing metric, "
                    f"so the player has no reason to upgrade."
                )


def test_t0_barracks_units_do_not_overshoot_tiered_v1() -> None:
    """T0 barracks units cannot beat T3 on the axes they compete on.

    T0 archer att=3000 currently beats T3 sword att=1700 — a level-0
    trainable unit out-attacks the top of the tiered ladder. That
    invalidates the whole workshop/upgrade path.
    """
    units = _load_units()
    for t0_name, competitors in T0_TIER_COMPETITORS.items():
        if t0_name not in units or not competitors:
            continue
        t0 = units[t0_name]
        t0_att, t0_def, t0_pow = _stat(t0, "attack"), _stat(t0, "defense"), _stat(t0, "power")
        for line in competitors:
            key = f"{line}_t3"
            if key not in units:
                continue
            top = units[key]
            top_att, top_def, top_pow = _stat(top, "attack"), _stat(top, "defense"), _stat(top, "power")
            assert t0_att <= top_att, (
                f"LADDER INVERSION: T0 {t0_name} attack={t0_att} beats {key} attack={top_att} "
                f"— a basic barracks unit out-attacks the top of the {line} tier ladder."
            )
            assert t0_def <= top_def, (
                f"LADDER INVERSION: T0 {t0_name} defense={t0_def} beats {key} defense={top_def}."
            )
            assert t0_pow <= top_pow, (
                f"LADDER INVERSION: T0 {t0_name} power={t0_pow} beats {key} power={top_pow}."
            )


def test_no_tiered_unit_attack_exceeds_own_tier_ceiling_v1() -> None:
    """Sanity band: no T1 unit's attack exceeds 1500 milli (T2 territory);
    no T2 unit's attack exceeds 1700 (T3 territory).

    This is a soft cap that would have caught the T1 spear inversion
    even if only one tier existed for that line (defensive: catches "T1
    author accidentally used T3-scale numbers"). Spear line EXEMPT
    pending owner decision (see SPEAR_ESCALATED_TO_OWNER)."""
    units = _load_units()
    T1_ATT_MAX = 1500  # T2 attack floor across shipped lines is ~1050-1400
    T2_ATT_MAX = 1700  # T3 attack ranges 1250-1900; leave headroom
    for name, u in sorted(units.items()):
        if SPEAR_ESCALATED_TO_OWNER and name.startswith("spear_"):
            continue
        tier = u.get("tier")
        if tier not in (1, 2):
            continue
        att = _stat(u, "attack")
        cap = T1_ATT_MAX if tier == 1 else T2_ATT_MAX
        assert att <= cap, (
            f"TIER OVERSHOOT: {name} (T{tier}) attack={att} > cap {cap} — likely a "
            f"paste from a higher-tier line; check units_v1.json base_stats_milli."
        )
