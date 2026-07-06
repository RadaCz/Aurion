from __future__ import annotations

import json
import tempfile
from pathlib import Path

from tools.game_loot_drop_evidence import export_game_loot_drop_evidence


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def test_game_loot_drop_evidence_ok_v1() -> None:
    rr = _repo_root()
    with tempfile.TemporaryDirectory() as d:
        work_root = Path(d)
        export_game_loot_drop_evidence(repo_root=rr, work_root=work_root)
        p = work_root / "reports" / "game_loot_drop_evidence.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        assert obj.get("schema") == "game_loot_drop_evidence_v1"
        assert obj.get("ok") is True, obj
        assert int(obj.get("violations_total") or 0) == 0
