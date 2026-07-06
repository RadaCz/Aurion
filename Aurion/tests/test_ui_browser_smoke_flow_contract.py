from __future__ import annotations
import pytest

pytestmark = [pytest.mark.t1, pytest.mark.smoke, pytest.mark.ui, pytest.mark.contract]

from pathlib import Path

def test_ui_browser_smoke_has_live_flow_hooks() -> None:
    root = Path(__file__).resolve().parents[1]
    txt = (root / "tools" / "ui_browser_smoke.py").read_text(encoding="utf-8")

    # Live flow must seed demo state and try report->replay.
    assert "devSeedDemo" in txt
    assert "replayFromLoadedReport" in txt
