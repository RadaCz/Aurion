from __future__ import annotations

from pathlib import Path

from game.gear.gear_law import (
    derive_legacy_shards_view,
    ensure_shard_namespaces,
    load_gear_law_contract,
)


def test_shard_namespaces_are_separated_v1() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    law = load_gear_law_contract(repo_root=repo_root)

    hero = {
        "hero_id": "h1",
        # legacy mixed surface
        "shards": {
            "shard_t1": 7,
            "uncommon_shard": 3,
            "mystery_legacy_shard": 2,
        },
    }

    ensure_shard_namespaces(hero=hero, law=law)
    derive_legacy_shards_view(hero=hero, law=law)

    assert isinstance(hero.get("tier_shards"), dict)
    assert isinstance(hero.get("rarity_shards"), dict)
    assert isinstance(hero.get("shards"), dict)

    tier = hero["tier_shards"]
    rarity = hero["rarity_shards"]
    legacy = hero["shards"]

    # Tier keys go to tier_shards.
    assert int(tier.get("shard_t1") or 0) == 7
    # Unknown legacy shard keys stay in tier_shards to preserve old crafting semantics.
    assert int(tier.get("mystery_legacy_shard") or 0) == 2

    # Rarity tokens go to rarity_shards.
    assert int(rarity.get("uncommon_shard") or 0) == 3
    assert "shard_t1" not in rarity

    # Legacy derived view is union.
    assert int(legacy.get("shard_t1") or 0) == 7
    assert int(legacy.get("mystery_legacy_shard") or 0) == 2
    assert int(legacy.get("uncommon_shard") or 0) == 3
