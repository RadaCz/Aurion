from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple


class HeroRngStatsError(AssertionError):
    """Fail-closed contract / roll violations."""


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None


def load_hero_rng_stats_contract(*, repo_root: Path) -> Dict[str, Any]:
    p = repo_root / "game" / "contracts" / "game_hero_rng_stats_contract_v1.json"
    obj = _read_json(p)
    if not isinstance(obj, dict) or str(obj.get("schema") or "") != "game_hero_rng_stats_contract_v1":
        raise HeroRngStatsError("hero_rng_stats_contract_invalid")

    allowed_stats = obj.get("allowed_stats")
    if not isinstance(allowed_stats, list) or not all(isinstance(x, str) and x for x in allowed_stats):
        raise HeroRngStatsError("hero_rng_stats_contract_bad_allowed_stats")

    rarity_budget = obj.get("rarity_stat_budget")
    if not isinstance(rarity_budget, dict) or not all(isinstance(k, str) and isinstance(v, int) for k, v in rarity_budget.items()):
        raise HeroRngStatsError("hero_rng_stats_contract_bad_rarity_budget")
    if any(int(v) < 0 for v in rarity_budget.values()):
        raise HeroRngStatsError("hero_rng_stats_contract_negative_budget")

    slot_whitelist = obj.get("slot_stat_whitelist")
    if not isinstance(slot_whitelist, dict):
        raise HeroRngStatsError("hero_rng_stats_contract_bad_slot_whitelist")
    for slot, stats in slot_whitelist.items():
        if not isinstance(slot, str) or not slot:
            raise HeroRngStatsError("hero_rng_stats_contract_bad_slot_key")
        if not isinstance(stats, list) or not all(isinstance(x, str) and x for x in stats):
            raise HeroRngStatsError("hero_rng_stats_contract_bad_slot_values")

    ranges = obj.get("stat_ranges_by_rarity")
    if not isinstance(ranges, dict):
        raise HeroRngStatsError("hero_rng_stats_contract_bad_ranges")
    for rarity, rmap in ranges.items():
        if not isinstance(rarity, str) or not rarity:
            raise HeroRngStatsError("hero_rng_stats_contract_bad_rarity_key")
        if not isinstance(rmap, dict):
            raise HeroRngStatsError("hero_rng_stats_contract_bad_rarity_map")
        for stat, bounds in rmap.items():
            if not isinstance(stat, str) or not stat:
                raise HeroRngStatsError("hero_rng_stats_contract_bad_stat_key")
            if not isinstance(bounds, list) or len(bounds) != 2:
                raise HeroRngStatsError("hero_rng_stats_contract_bad_bounds")
            lo, hi = bounds[0], bounds[1]
            if not isinstance(lo, int) or not isinstance(hi, int) or lo > hi:
                raise HeroRngStatsError("hero_rng_stats_contract_bad_bounds")

    return obj


def _lcg_step(seed: int) -> int:
    # Deterministic, platform-independent.
    return (int(seed) * 1103515245 + 12345) & 0x7FFFFFFF


def _range_for(*, contract: Dict[str, Any], rarity: str, stat: str) -> Tuple[int, int]:
    ranges = contract.get("stat_ranges_by_rarity") if isinstance(contract.get("stat_ranges_by_rarity"), dict) else {}
    rmap = ranges.get(str(rarity)) if isinstance(ranges, dict) else None
    if not isinstance(rmap, dict):
        raise HeroRngStatsError("hero_rng_stats_missing_rarity_ranges")
    bounds = rmap.get(str(stat))
    if not isinstance(bounds, list) or len(bounds) != 2:
        raise HeroRngStatsError("hero_rng_stats_missing_stat_range")
    lo, hi = bounds[0], bounds[1]
    if not isinstance(lo, int) or not isinstance(hi, int) or lo > hi:
        raise HeroRngStatsError("hero_rng_stats_invalid_range")
    return int(lo), int(hi)


def roll_stats(*, seed_int: int, rarity: str, slot: str, contract: Dict[str, Any]) -> Dict[str, int]:
    """Deterministically roll hero RNG stats under a contract.

    Returns a dict of {stat_name: value}. No side-effects.
    """

    rarity_s = str(rarity)
    slot_s = str(slot)

    # Content may use legacy slot names (e.g. head/body) while the contract
    # uses normalized slots (e.g. helmet/armor). Normalize here so the SSOT
    # roll stays fail-closed but compatible.
    slot_aliases = {
        "head": "helmet",
        "body": "armor",
        "feet": "boots",
    }
    slot_s = str(slot_aliases.get(slot_s, slot_s))

    allowed_stats = contract.get("allowed_stats") if isinstance(contract.get("allowed_stats"), list) else []
    allowed_set = {str(x) for x in allowed_stats if isinstance(x, str) and x}
    if not allowed_set:
        raise HeroRngStatsError("hero_rng_stats_no_allowed_stats")

    rarity_budget = contract.get("rarity_stat_budget") if isinstance(contract.get("rarity_stat_budget"), dict) else {}
    budget = rarity_budget.get(rarity_s)
    if not isinstance(budget, int) or budget < 0:
        raise HeroRngStatsError("hero_rng_stats_unknown_rarity")

    slot_whitelist = contract.get("slot_stat_whitelist") if isinstance(contract.get("slot_stat_whitelist"), dict) else {}
    wl = slot_whitelist.get(slot_s)
    if not isinstance(wl, list) or not all(isinstance(x, str) and x for x in wl):
        raise HeroRngStatsError("hero_rng_stats_unknown_slot")

    candidates: List[str] = sorted({str(x) for x in wl if str(x) in allowed_set})
    if not candidates:
        raise HeroRngStatsError("hero_rng_stats_empty_candidate_set")

    # Roll up to budget stats without replacement.
    n = min(int(budget), len(candidates))
    seed = int(seed_int) & 0x7FFFFFFF
    out: Dict[str, int] = {}

    pool = list(candidates)
    for _ in range(n):
        seed = _lcg_step(seed)
        idx = int(seed) % len(pool)
        stat = pool.pop(idx)

        seed = _lcg_step(seed)
        lo, hi = _range_for(contract=contract, rarity=rarity_s, stat=stat)
        span = int(hi - lo + 1)
        val = int(lo) + (int(seed) % span)
        out[stat] = int(val)

    # Final validation (fail-closed).
    for k, v in out.items():
        if k not in allowed_set:
            raise HeroRngStatsError("hero_rng_stats_stat_not_allowed")
        lo, hi = _range_for(contract=contract, rarity=rarity_s, stat=k)
        if not isinstance(v, int) or v < lo or v > hi:
            raise HeroRngStatsError("hero_rng_stats_value_out_of_range")

    return out
