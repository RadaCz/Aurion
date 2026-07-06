"""D1.3B: legendary/mythic HERO_GEAR template coverage."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from game.mvp.dungeon_raid import _pick_hero_gear_drop_from_loot_table

REPO = Path(__file__).resolve().parents[1]
GEAR = REPO / "game" / "content" / "gear_v1.json"
TABLES = REPO / "game" / "content" / "gear_drop_tables_v1.json"
LAW = REPO / "game" / "contracts" / "game_gear_law_contract_v1.json"
SLOTS = ("head", "body", "weapon")
HIGH_RARITIES = ("legendary", "mythic")


def _load() -> tuple[list[dict], dict, list[str]]:
    gear = json.loads(GEAR.read_text(encoding="utf-8"))
    tables = json.loads(TABLES.read_text(encoding="utf-8"))
    law = json.loads(LAW.read_text(encoding="utf-8"))
    order = list((law.get("hero_gear_rules") or {}).get("rarity_order") or [])
    return list(gear.get("gear_templates") or []), tables, order


def test_positive_weight_rarity_has_template() -> None:
    temps, tables, order = _load()
    by_rarity = {}
    for t in temps:
        by_rarity.setdefault(str(t.get("rarity") or ""), []).append(t)
    dtt = ((tables.get("hero_gear_drops") or {}).get("dungeon_tier_tables") or {})
    for tier_key, table in sorted(dtt.items()):
        rw = (table or {}).get("rarity_weights") or {}
        for rarity in order:
            if int(rw.get(rarity) or 0) > 0:
                assert by_rarity.get(rarity), f"tier {tier_key} weight>0 for {rarity} but no template"


@pytest.mark.parametrize("rarity", HIGH_RARITIES)
def test_legendary_mythic_cover_all_slots(rarity: str) -> None:
    temps, _, _ = _load()
    slots = {str(t.get("slot") or "") for t in temps if str(t.get("rarity") or "") == rarity}
    for slot in SLOTS:
        assert slot in slots, (rarity, slot)


@pytest.mark.parametrize("rarity", HIGH_RARITIES)
def test_forced_high_rarity_roll_mints_hero_gear(rarity: str) -> None:
    temps, tables, _ = _load()
    tier_tab = (((tables.get("hero_gear_drops") or {}).get("dungeon_tier_tables") or {})
                .get("3") or {})
    rw = tier_tab.get("rarity_weights") or {}
    assert int(rw.get(rarity) or 0) > 0
    for i in range(128):
        roll_hex = hashlib.sha256(f"forced_{rarity}_{i}".encode("utf-8")).hexdigest()
        rarity_roll = int(roll_hex[:8], 16)
        pairs = [(k, int(w)) for k, w in sorted(rw.items()) if int(w or 0) > 0]
        total = sum(w for _, w in pairs)
        pick = rarity_roll % total
        acc = 0
        rolled = ""
        for k, w in pairs:
            acc += w
            if pick < acc:
                rolled = k
                break
        if rolled != rarity:
            continue
        picked = _pick_hero_gear_drop_from_loot_table(
            repo_root=REPO, tier=3, roll_hex=roll_hex, gear_templates=temps,
        )
        assert picked is not None, (rarity, i)
        assert str(picked.get("rarity") or "") == rarity
        return
    pytest.fail(f"no {rarity} roll in 128 tries")


def test_forced_legendary_via_tier3_table_mints_gear() -> None:
    temps, tables, _ = _load()
    rw = (((tables.get("hero_gear_drops") or {}).get("dungeon_tier_tables") or {})
          .get("3") or {}).get("rarity_weights") or {}
    assert int(rw.get("legendary") or 0) > 0
    for i in range(64):
        roll_hex = hashlib.sha256(f"legendary_t3_{i}".encode("utf-8")).hexdigest()
        rarity_roll = int(roll_hex[:8], 16)
        pairs = [(k, int(w)) for k, w in sorted(rw.items()) if int(w or 0) > 0]
        total = sum(w for _, w in pairs)
        pick = rarity_roll % total
        acc = 0
        rolled = ""
        for k, w in pairs:
            acc += w
            if pick < acc:
                rolled = k
                break
        if rolled != "legendary":
            continue
        picked = _pick_hero_gear_drop_from_loot_table(
            repo_root=REPO, tier=3, roll_hex=roll_hex, gear_templates=temps,
        )
        assert picked is not None
        assert str(picked.get("rarity") or "") == "legendary"
        return
    pytest.fail("no legendary roll in 64 tries")


def test_seed1_t3_still_helmet_epic() -> None:
    temps, tables, order = _load()
    seed, x, y, pid, tier = 1, -14, -21, "p1", 3
    h = hashlib.sha256(f"gear_shard_seed_v1|{seed}|{x}|{y}|{pid}|shards".encode("utf-8")).hexdigest()
    rw = (((tables.get("hero_gear_drops") or {}).get("dungeon_tier_tables") or {})
          .get(str(tier)) or {}).get("rarity_weights") or {}
    roll = int(h[:8], 16)
    pairs = [(k, int(w)) for k, w in sorted(rw.items()) if int(w or 0) > 0]
    total = sum(w for _, w in pairs)
    pick = roll % total
    acc = 0
    rarity = ""
    for k, w in pairs:
        acc += w
        if pick < acc:
            rarity = k
            break
    pool = sorted([g for g in temps if str(g.get("rarity") or "") == rarity], key=lambda g: str(g.get("id") or ""))
    chosen = pool[int(h[8:16], 16) % len(pool)]
    assert chosen["id"] == "helmet_epic"


def test_gear_drop_tables_proof_covers_templates(tmp_path: Path) -> None:
    from tools.game_gear_drop_tables_proof import build_game_gear_drop_tables_proof

    proof = build_game_gear_drop_tables_proof(repo_root=REPO)
    assert proof["ok"] is True, proof.get("violations")
