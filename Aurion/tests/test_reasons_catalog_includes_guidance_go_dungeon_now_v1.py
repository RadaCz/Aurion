import json
from pathlib import Path


def test_reasons_catalog_includes_guidance_go_dungeon_now_v1() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    p = repo_root / "game" / "content" / "ui" / "reasons_v1.json"
    assert p.exists()
    doc = json.loads(p.read_text(encoding="utf-8"))
    reasons = doc.get("reasons")
    assert isinstance(reasons, dict)
    assert "GUIDE_GO_DUNGEON_NOW" in reasons
