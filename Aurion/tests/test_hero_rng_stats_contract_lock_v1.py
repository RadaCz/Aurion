import json
from pathlib import Path

import pytest


def _load_repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def test_hero_rng_stats_roll_is_deterministic_and_valid_v1():
    repo_root = _load_repo_root()

    from game.gear.hero_stats_roll_v1 import load_hero_rng_stats_contract, roll_stats

    contract = load_hero_rng_stats_contract(repo_root=repo_root)

    stats_a = roll_stats(seed_int=123456, rarity="common", slot="weapon", contract=contract)
    stats_b = roll_stats(seed_int=123456, rarity="common", slot="weapon", contract=contract)
    assert stats_a == stats_b

    # Validity: only whitelisted stats, values within declared ranges, budget <= rarity budget
    allowed = set(contract.get("allowed_stats") or [])
    slot_whitelist = set((contract.get("slot_stat_whitelist") or {}).get("weapon") or [])
    assert set(stats_a.keys()).issubset(allowed)
    assert set(stats_a.keys()).issubset(slot_whitelist)

    budget = int((contract.get("rarity_stat_budget") or {}).get("common") or 0)
    assert 0 < len(stats_a) <= budget

    ranges = contract.get("stat_ranges_by_rarity") or {}
    per = ranges.get("common") or {}
    for k, v in stats_a.items():
        bounds = per.get(k)
        assert isinstance(bounds, list) and len(bounds) == 2
        lo, hi = int(bounds[0]), int(bounds[1])
        assert lo <= int(v) <= hi


def test_hero_rng_stats_contract_rejects_unknown_slot_v1():
    repo_root = _load_repo_root()
    from game.gear.hero_stats_roll_v1 import load_hero_rng_stats_contract, roll_stats, HeroRngStatsError

    contract = load_hero_rng_stats_contract(repo_root=repo_root)
    with pytest.raises(HeroRngStatsError):
        roll_stats(seed_int=1, rarity="common", slot="no_such_slot", contract=contract)
