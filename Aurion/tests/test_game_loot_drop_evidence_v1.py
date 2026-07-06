import json
from pathlib import Path

from tools.game_loot_drop_evidence import export_game_loot_drop_evidence


def _read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_game_loot_drop_evidence_is_deterministic_and_nontrivial(tmp_path):
    w1 = tmp_path / "w1"
    w2 = tmp_path / "w2"
    w1.mkdir()
    w2.mkdir()

    repo_root = Path(__file__).resolve().parents[1]

    export_game_loot_drop_evidence(repo_root=repo_root, work_root=w1)
    export_game_loot_drop_evidence(repo_root=repo_root, work_root=w2)

    p1 = w1 / "reports" / "game_loot_drop_evidence.json"
    p2 = w2 / "reports" / "game_loot_drop_evidence.json"

    t1 = p1.read_text(encoding="utf-8")
    t2 = p2.read_text(encoding="utf-8")
    assert t1 == t2

    doc = _read_json(p1)
    assert doc.get("schema") == "game_loot_drop_evidence_v1"
    assert doc.get("ok") is True

    dist = doc.get("rarity_distribution") or {}
    # Tier 3 should not be 100% a single rarity (content-driven).
    t3 = dist.get("3") or {}
    assert isinstance(t3, dict)
    nonzero = [k for k, v in t3.items() if int(v or 0) > 0]
    assert len(nonzero) >= 2
