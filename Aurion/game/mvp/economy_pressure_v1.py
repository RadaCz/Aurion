"""Economy pressure (deeper depth — Smyčka 1: village economy brain).

Pure, deterministic projection over a village's READ-ONLY status view that answers "why build next"
from real numbers (not frontend guesswork): which resource storage is near cap, which production is
the bottleneck, whether food is throttling the army, and whether the barracks is missing. The client
renders these as an Economy-pressure panel + a recommended building.

compute_economy_pressure(village_view) -> List[{kind, severity, summary, recommend}] (severity-sorted).
"""

from __future__ import annotations

from typing import Any, Dict, List

# Which building fixes a given resource's production.
_PROD_BUILDING = {"wood": "lumberyard", "clay": "clay_pit", "iron": "iron_mine", "food": "farm"}
_SEV = {"high": 0, "medium": 1, "low": 2}


def _int(d: Any, k: str) -> int:
    try:
        return int((d or {}).get(k) or 0)
    except (TypeError, ValueError):
        return 0


def compute_economy_pressure(village_view: Dict[str, Any]) -> List[Dict[str, Any]]:
    v = village_view if isinstance(village_view, dict) else {}
    res = v.get("resources") if isinstance(v.get("resources"), dict) else {}
    caps = v.get("caps") if isinstance(v.get("caps"), dict) else {}
    buildings = v.get("buildings") if isinstance(v.get("buildings"), dict) else {}
    eff = v.get("building_effects") if isinstance(v.get("building_effects"), dict) else {}
    prod = v.get("production") if isinstance(v.get("production"), dict) else {}
    if not prod:
        prod = eff.get("estimated_base_production_per_tick") if isinstance(eff.get("estimated_base_production_per_tick"), dict) else {}

    out: List[Dict[str, Any]] = []
    cap_default = _int(eff, "resource_cap")

    for r in ("wood", "clay", "iron", "food"):
        amt = _int(res, r)
        cap = _int(caps, r) or cap_default
        # 1) storage near cap -> production is wasted; build a warehouse.
        if cap > 0 and amt >= int(cap * 0.9):
            out.append({
                "kind": "storage_near_cap", "severity": "high" if amt >= cap else "medium",
                "summary": f"{r.capitalize()} storage is almost full ({amt}/{cap}) — production is being wasted.",
                "summary_key": f"economy.storageNearCap.{r}",
                "summary_params": {"amt": amt, "cap": cap},
                "recommend": "warehouse",
            })
        # 2) zero/low production -> build the producer for that resource.
        p = _int(prod, r)
        if p <= 0:
            out.append({
                "kind": "no_production", "severity": "high" if r == "food" else "medium",
                "summary": f"No {r} production — the economy will stall.",
                "summary_key": f"economy.noProduction.{r}",
                "summary_params": {},
                "recommend": _PROD_BUILDING.get(r, ""),
            })

    # 3) food throttles the army (no surplus to feed more troops).
    if _int(prod, "food") <= 1 and _int(buildings, "farm") < 1 and _int(buildings, "crop_field") < 1:
        out.append({
            "kind": "food_limits_army", "severity": "high",
            "summary": "Food limits your army — no Crop Field means no more troops trained.",
            "summary_key": "economy.foodLimitsArmy",
            "summary_params": {},
            "recommend": "farm",
        })

    # 4) no barracks -> can't train archers/scouts.
    if _int(buildings, "barracks") < 1:
        out.append({
            "kind": "no_barracks", "severity": "low",
            "summary": "Without a Barracks you can only train militia — build one for archers and scouts.",
            "summary_key": "economy.noBarracks",
            "summary_params": {},
            "recommend": "barracks",
        })

    out.sort(key=lambda it: _SEV.get(str(it.get("severity")), 9))
    # Dedup identical recommendations (keep the most severe).
    seen = set()
    uniq: List[Dict[str, Any]] = []
    for it in out:
        key = (it.get("kind"), it.get("recommend"))
        if key in seen:
            continue
        seen.add(key)
        uniq.append(it)
    return uniq[:4]
