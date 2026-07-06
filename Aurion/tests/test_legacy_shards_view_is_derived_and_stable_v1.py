from __future__ import annotations

from pathlib import Path

from game.gear.gear_law import (
    mirror_rarity_shards_into_shards,
    load_gear_law_contract,
)


def test_legacy_shards_view_is_derived_and_stable_v1() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    law = load_gear_law_contract(repo_root=repo_root)

    hero = {
        "hero_id": "h1",
        "tier_shards": {"shard_t1": 5},
        "rarity_shards": {"uncommon_shard": 4},
        # legacy should be overwritten as derived view
        "shards": {"junk": 999},
    }

    mirror_rarity_shards_into_shards(hero=hero, law=law)
    assert hero.get("shards") == {
        "junk": 999,
        "shard_t1": 5,
        "uncommon_shard": 4,
    }

    # Update namespaces and re-derive; ordering and values must be stable.
    hero["tier_shards"]["shard_t2"] = 1
    hero["rarity_shards"]["uncommon_shard"] = 0
    mirror_rarity_shards_into_shards(hero=hero, law=law)

    assert hero.get("shards") == {
        "junk": 999,
        "shard_t1": 5,
        "shard_t2": 1,
        "uncommon_shard": 0,
    }
