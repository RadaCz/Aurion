from __future__ import annotations

import json
from pathlib import Path

from tools.game_gear_law_proof import export_game_gear_law_proof


def _w(p: Path, obj: object) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _r(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def test_gear_law_proof_rejects_token_collisions_v1(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    work = tmp_path / "work"

    # Minimal contract + registry
    _w(
        repo / "game" / "contracts" / "game_gear_law_contract_v1.json",
        {
            "schema": "game_gear_law_contract_v1",
            "squad_gear_rules": {
                "blueprint_required": True,
                "salvage_allowed": False,
                "rarity_allowed": False,
                "rng_stats_allowed": False,
            },
            "squad_tier_order": ["t1", "t2", "t3"],
            "squad_tier_detect_suffix_map": {"_t1": "t1", "_t2": "t2", "_t3": "t3"},
            "squad_salvage_reject_code": "gear_law_squad_salvage_forbidden",
            "hero_gear_rules": {
                "blueprint_required": False,
                "salvage_allowed": True,
                "rarity_allowed": True,
                "rng_stats_allowed": True,
                "rarity_order": ["common", "uncommon", "rare", "epic", "legendary", "mythic"],
                "salvage_yield_map": {
                    "common": "uncommon_shard",
                    "uncommon": "rare_shard",
                    "rare": "epic_shard",
                    "epic": "legendary_shard",
                    "legendary": "mythic_essence",
                    "mythic": "mythic_essence",
                },
            },
            "hero_salvage_reject_code": "gear_law_hero_salvage_forbidden",
            # Collision on purpose: shard_t1 is a tier-shard token used in crafting recipes.
            "hero_shard_token_order": ["shard_t1", "uncommon_shard"],
            "shard_recipe": {"shards_required": 10, "output": "random_item_same_rarity"},
        },
    )
    _w(
        repo / "game" / "config" / "game_law_registry_v1.json",
        {
            "schema": "game_law_registry_v1",
            "active_gear_law_contract_path": "game/contracts/game_gear_law_contract_v1.json",
        },
    )

    # Minimal content: no squad gear, no hero templates (still valid proof surface).
    _w(repo / "game" / "content" / "items" / "gear_v1.json", {"schema": "items_v1", "gear": {}})
    _w(repo / "game" / "content" / "gear_v1.json", {"schema": "gear_v1", "gear_templates": []})

    # Crafting recipes define tier-shard tokens.
    _w(
        repo / "game" / "content" / "crafting" / "recipes_v1.json",
        {
            "schema": "crafting_recipes_v2",
            "recipes": {
                "bp_demo": {
                    "mats": {"iron_scrap": 1},
                    "out": "wall_spikes_t1",
                    "out_type": "equipment",
                    "shards": {"shard_t1": 1},
                }
            },
        },
    )

    export_game_gear_law_proof(repo_root=repo, work_root=work)
    rep = _r(work / "reports" / "game_gear_law_proof.json")
    assert rep.get("ok") is False
    codes = [v.get("code") for v in (rep.get("violations") or []) if isinstance(v, dict)]
    assert "hero_shard_token_collides_with_tier_shards" in codes
