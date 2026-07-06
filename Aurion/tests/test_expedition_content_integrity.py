import json
from pathlib import Path


def test_expedition_templates_index_matches_files():
    repo = Path(__file__).resolve().parents[1]
    base = repo / "game" / "content" / "expeditions"
    idx = base / "index.json"
    assert idx.exists()
    obj = json.loads(idx.read_text(encoding="utf-8"))

    items = obj.get("items")
    assert isinstance(items, list) and len(items) >= 10

    for it in items:
        assert isinstance(it, dict)
        key = str(it.get("key") or "").strip()
        assert key
        p = base / f"{key}.json"
        assert p.exists(), f"Missing expedition file for key={key}"

        exp = json.loads(p.read_text(encoding="utf-8"))
        assert isinstance(exp, dict)
        assert exp.get("key") == key
