"""612 — Real Player Click Contract: all player actions present in web UI sources."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_player_ui_action_contract_v1(tmp_path: Path) -> None:
    """All required player actions have UI signal + backend reference in web UI sources."""
    from tools.player_ui_action_contract_v1 import run_proof, REQUIRED_ACTIONS

    report_path = tmp_path / "player_ui_action_contract_v1.json"
    doc = run_proof(report_path)

    assert report_path.exists(), "Report was not written"
    raw = json.loads(report_path.read_text(encoding="utf-8"))
    assert raw.get("schema") == "player_ui_action_contract_v1"
    assert len(raw.get("actions") or []) == len(REQUIRED_ACTIONS)

    missing = doc.get("missing") or []
    assert missing == [], (
        f"Player UI actions missing ui_signal or handler: {missing}\n"
        "Wire these actions to their backend endpoints/commands in the UI source files."
    )
    assert doc.get("ok") is True
