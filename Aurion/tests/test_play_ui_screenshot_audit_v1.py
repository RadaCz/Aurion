"""Static play UI audit gate."""

from __future__ import annotations

from tools.play_ui_screenshot_audit_v1 import run_play_ui_audit


def test_play_ui_screenshot_audit_passes():
    doc = run_play_ui_audit()
    assert doc.get("verdict") == "PLAY_UI_AUDIT_PASS", doc.get("failed_checks")
