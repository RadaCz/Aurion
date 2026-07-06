from __future__ import annotations

import json
from pathlib import Path

from game.mvp.dungeon_raid import _pick_hero_gear_drop_from_loot_table


def test_dungeon_drop_tables_used_v1(tmp_path: Path) -> None:
    # Arrange: create a minimal repo_root with gear_drop_tables_v1.json only.
    repo_root = tmp_path
    content_dir = repo_root / "game" / "content"
    content_dir.mkdir(parents=True, exist_ok=True)
    drop_tables = {
        "schema": "gear_drop_tables_v1",
        "hero_gear_drops": {
            "dungeon_tier_tables": {
                "1": {
                    "rarity_weights": {
                        "common": 0,
                        "uncommon": 100,
                        "rare": 0,
                        "epic": 0,
                        "legendary": 0,
                        "mythic": 0,
                    }
                }
            }
        },
    }
    (content_dir / "gear_drop_tables_v1.json").write_text(json.dumps(drop_tables), encoding="utf-8")

    gear_templates = [
        {"id": "g_common_1", "rarity": "common", "slot": "head", "name": "C", "affix": ""},
        {"id": "g_uncommon_1", "rarity": "uncommon", "slot": "head", "name": "U", "affix": ""},
    ]

    # Act: choose for tier 1, any roll hex.
    picked = _pick_hero_gear_drop_from_loot_table(
        repo_root=repo_root,
        tier=1,
        roll_hex="deadbeefcafebabe",
        gear_templates=gear_templates,
    )

    # Assert: uses gear_drop_tables_v1.json, so must pick uncommon template.
    assert isinstance(picked, dict)
    assert picked.get("id") == "g_uncommon_1"