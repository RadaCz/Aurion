"""Contract test for player_journey_ui_proof_v1."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_player_journey_ui_proof_all_paths_found_v1(tmp_path: Path) -> None:
    """All required journey API paths are referenced in the web UI sources."""
    from tools.player_journey_ui_proof_v1 import run_proof, REQUIRED_JOURNEY_PATHS

    report_path = tmp_path / "player_journey_ui_proof_v1.json"
    doc = run_proof(report_path)

    assert report_path.exists(), "Report was not written"
    raw = json.loads(report_path.read_text(encoding="utf-8"))
    assert raw.get("schema") == "player_journey_ui_proof_v1"
    assert isinstance(raw.get("paths"), list)
    assert len(raw["paths"]) == len(REQUIRED_JOURNEY_PATHS)

    missing = doc.get("missing") or []
    assert missing == [], (
        f"Journey API paths missing from UI sources: {missing}\n"
        "Add these endpoint strings to the web UI HTML or JS files."
    )
    assert doc.get("ok") is True
