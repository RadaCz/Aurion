from __future__ import annotations

import hashlib
import json
from pathlib import Path


def _load(repo_root: Path) -> dict:
    p = repo_root / "game" / "content" / "faucets" / "dungeon_key_drops_v1.json"
    assert p.exists()
    obj = json.loads(p.read_text(encoding="utf-8"))
    assert isinstance(obj, dict)
    return obj


def _pick(table: list[dict], drop_hash: str) -> str | None:
    total = 0
    variants: list[tuple[int, str | None]] = []
    for v in table:
        assert isinstance(v, dict)
        w = int(v.get("weight") or 0)
        assert w > 0
        variants.append((w, v.get("item_id")))
        total += w
    r = int(drop_hash[:8], 16) % total
    acc = 0
    for w, item_id in variants:
        acc += w
        if r < acc:
            return None if item_id is None else str(item_id)
    return None if variants[-1][1] is None else str(variants[-1][1])


def test_dungeon_key_drop_tables_sum_to_10000() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    doc = _load(repo_root)
    drops = doc.get("drops")
    assert isinstance(drops, dict)
    for k in ("tier_1", "tier_2", "tier_3"):
        table = drops.get(k)
        assert isinstance(table, list)
        total = sum(int(v.get("weight") or 0) for v in table if isinstance(v, dict))
        assert total == 10000


def test_dungeon_key_drop_deterministic_pick() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    doc = _load(repo_root)
    drops = doc.get("drops")
    assert isinstance(drops, dict)
    table = drops.get("tier_1")
    assert isinstance(table, list)
    seed = "key_drop_seed_v1|1|5|7|player_x|clear".encode("utf-8")
    h = hashlib.sha256(seed).hexdigest()
    a = _pick(table, h)
    b = _pick(table, h)
    assert a == b
