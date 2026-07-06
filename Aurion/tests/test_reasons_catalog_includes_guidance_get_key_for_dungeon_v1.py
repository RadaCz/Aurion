import json
from pathlib import Path


def test_reasons_catalog_includes_guidance_get_key_for_dungeon_v1() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    p = repo_root / "game" / "content" / "ui" / "reasons_v1.json"
    assert p.exists()
    doc = json.loads(p.read_text(encoding="utf-8"))
    reasons = doc.get("reasons")
    assert isinstance(reasons, dict)
    assert "GUIDE_GET_KEY_FOR_DUNGEON" in reasons
