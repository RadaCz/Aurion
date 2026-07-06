import json
from pathlib import Path


def test_expedition_index_has_items_and_files_exist():
    repo = Path(__file__).resolve().parents[1]
    base = repo / "game" / "content" / "expeditions"
    idx = base / "index.json"
    assert idx.exists(), "missing game/content/expeditions/index.json"

    obj = json.loads(idx.read_text(encoding="utf-8"))
    assert isinstance(obj, dict)
    items = obj.get("items")
    assert isinstance(items, list)
    assert len(items) >= 10
    for it in items:
        assert isinstance(it, dict)
        key = str(it.get("key") or "").strip()
        assert key
        p = base / f"{key}.json"
        assert p.exists(), f"missing template file for key={key}"
