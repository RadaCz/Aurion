"""619/624 — Player UI After-Action Report Panel: static presence contract.

Verifies that the front-end wires up the after-action report panel:
  1. ui_reports.js defines loadLastActionReport and fetches /api/game/last_action_report
  2. ui_map.js exposes __ui_map_showLastActionReport that calls loadLastActionReport
  3. Web UI index.html contains real DOM element #lastActionReportPanel
  4. Telegram index.html contains the same DOM element
  5. Telegram ui_reports.js and ui_map.js have symmetric wiring
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_UI_REPORTS = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_reports.js"
_UI_MAP = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_map.js"
_INDEX = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
_TG_INDEX = ROOT / "clients" / "telegram_mini_app" / "static" / "index.html"
_TG_REPORTS = ROOT / "clients" / "telegram_mini_app" / "static" / "ui" / "modules" / "ui_reports.js"
_TG_MAP = ROOT / "clients" / "telegram_mini_app" / "static" / "ui" / "modules" / "ui_map.js"


def test_ui_reports_has_last_action_report_fetch_v1() -> None:
    """ui_reports.js defines loadLastActionReport and fetches the endpoint."""
    assert _UI_REPORTS.exists(), f"ui_reports.js not found: {_UI_REPORTS}"
    src = _UI_REPORTS.read_text(encoding="utf-8")
    assert "loadLastActionReport" in src, "loadLastActionReport function not defined in ui_reports.js"
    assert "/api/game/last_action_report" in src, "/api/game/last_action_report fetch not found in ui_reports.js"
    assert "lastActionReportPanel" in src, "panel element id 'lastActionReportPanel' not referenced in ui_reports.js"


def test_ui_map_exposes_show_last_action_report_v1() -> None:
    """ui_map.js exposes __ui_map_showLastActionReport that calls loadLastActionReport."""
    assert _UI_MAP.exists(), f"ui_map.js not found: {_UI_MAP}"
    src = _UI_MAP.read_text(encoding="utf-8")
    assert "__ui_map_showLastActionReport" in src, "__ui_map_showLastActionReport not found in ui_map.js"
    assert "loadLastActionReport" in src, "loadLastActionReport not referenced in ui_map.js"


def test_ui_reports_last_action_report_fields_documented_v1() -> None:
    """ui_reports.js references action_type, status, summary (the required after-action fields)."""
    src = _UI_REPORTS.read_text(encoding="utf-8")
    for field in ("action_type", "status", "summary"):
        assert field in src, f"required field {field!r} not referenced in ui_reports.js"


def test_web_ui_has_visible_last_action_panel_dom_v1() -> None:
    """Web UI index.html contains real #lastActionReportPanel DOM element."""
    assert _INDEX.exists(), f"web UI index.html not found: {_INDEX}"
    src = _INDEX.read_text(encoding="utf-8")
    assert 'id="lastActionReportPanel"' in src, (
        "#lastActionReportPanel DOM element missing from web UI index.html"
    )


def test_telegram_ui_has_visible_last_action_panel_dom_v1() -> None:
    """Telegram index.html contains real #lastActionReportPanel DOM element."""
    assert _TG_INDEX.exists(), f"Telegram index.html not found: {_TG_INDEX}"
    src = _TG_INDEX.read_text(encoding="utf-8")
    assert 'id="lastActionReportPanel"' in src, (
        "#lastActionReportPanel DOM element missing from Telegram index.html"
    )


def test_telegram_ui_wires_last_action_report_v1() -> None:
    """Telegram ui_reports.js + ui_map.js have symmetric after-action wiring."""
    assert _TG_REPORTS.exists(), f"TG ui_reports.js not found: {_TG_REPORTS}"
    assert _TG_MAP.exists(), f"TG ui_map.js not found: {_TG_MAP}"

    reports = _TG_REPORTS.read_text(encoding="utf-8")
    ui_map = _TG_MAP.read_text(encoding="utf-8")

    assert "loadLastActionReport" in reports, "loadLastActionReport missing from TG ui_reports.js"
    assert "/api/game/last_action_report" in reports, "/api/game/last_action_report missing from TG ui_reports.js"
    assert "__ui_map_showLastActionReport" in ui_map, "__ui_map_showLastActionReport missing from TG ui_map.js"
