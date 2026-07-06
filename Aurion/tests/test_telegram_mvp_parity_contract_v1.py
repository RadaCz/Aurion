"""636 — Telegram MVP Parity Contract: TG mini app has same feature surface as Game web UI."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_TG = ROOT / "clients" / "telegram_mini_app" / "static"
_GAME = ROOT / "clients" / "game_api" / "web_ui"

_TG_INDEX = _TG / "index.html"
_GAME_INDEX = _GAME / "index.html"
_TG_REPORTS = _TG / "ui" / "modules" / "ui_reports.js"
_GAME_REPORTS = _GAME / "ui" / "modules" / "ui_reports.js"
_TG_MAP = _TG / "ui" / "modules" / "ui_map.js"
_GAME_MAP = _GAME / "ui" / "modules" / "ui_map.js"


def test_tg_index_has_profile_v1() -> None:
    """TG index.html references profile."""
    assert _TG_INDEX.exists()
    assert "profile" in _TG_INDEX.read_text(encoding="utf-8").lower()


def test_tg_index_has_village_v1() -> None:
    """TG index.html references village."""
    assert "village" in _TG_INDEX.read_text(encoding="utf-8").lower()


def test_tg_index_has_map_v1() -> None:
    """TG index.html references map."""
    assert "map" in _TG_INDEX.read_text(encoding="utf-8").lower()


def test_tg_index_has_last_action_report_panel_v1() -> None:
    """TG index.html has #lastActionReportPanel."""
    assert "lastActionReportPanel" in _TG_INDEX.read_text(encoding="utf-8")


def test_tg_index_has_export_proof_panel_v1() -> None:
    """TG index.html has #exportProofPanel."""
    assert "exportProofPanel" in _TG_INDEX.read_text(encoding="utf-8")


def test_tg_index_has_mafia_status_panel_v1() -> None:
    """TG index.html has #mafiaStatusPanel (Patch 626)."""
    assert "mafiaStatusPanel" in _TG_INDEX.read_text(encoding="utf-8")


def test_tg_index_has_portal_studio_links_v1() -> None:
    """TG index.html has Portal and Studio links (636 parity)."""
    src = _TG_INDEX.read_text(encoding="utf-8")
    assert "portalStudioLinks" in src, "missing #portalStudioLinks"
    assert "Portal" in src, "missing Portal link text"
    assert "Studio" in src, "missing Studio link text"


def test_tg_reports_has_load_last_action_report_v1() -> None:
    """TG ui_reports.js has loadLastActionReport function."""
    assert _TG_REPORTS.exists()
    assert "loadLastActionReport" in _TG_REPORTS.read_text(encoding="utf-8")


def test_tg_reports_has_load_export_proof_v1() -> None:
    """TG ui_reports.js has loadExportProof function (Patch 627)."""
    assert "loadExportProof" in _TG_REPORTS.read_text(encoding="utf-8")


def test_tg_reports_has_load_mafia_status_v1() -> None:
    """TG ui_reports.js has loadMafiaStatus function (Patch 626)."""
    assert "loadMafiaStatus" in _TG_REPORTS.read_text(encoding="utf-8")


def test_tg_map_has_tile_explain_reference_v1() -> None:
    """TG ui_map.js references tile_explain API path."""
    assert _TG_MAP.exists()
    assert "tile_explain" in _TG_MAP.read_text(encoding="utf-8")


def test_tg_parity_with_game_web_ui_panels_v1() -> None:
    """TG and Game web UI have the same key panels (lastActionReport, exportProof, mafiaStatus)."""
    tg = _TG_INDEX.read_text(encoding="utf-8")
    game = _GAME_INDEX.read_text(encoding="utf-8")

    panels = ["lastActionReportPanel", "exportProofPanel", "mafiaStatusPanel"]
    for panel in panels:
        in_tg = panel in tg
        in_game = panel in game
        assert in_tg == in_game, (
            f"Panel {panel!r} parity mismatch: TG={in_tg} Game={in_game}"
        )


def test_tg_parity_with_game_ui_reports_functions_v1() -> None:
    """TG and Game web UI have the same ui_reports.js functions."""
    tg = _TG_REPORTS.read_text(encoding="utf-8")
    game = _GAME_REPORTS.read_text(encoding="utf-8")

    funcs = ["loadLastActionReport", "loadExportProof", "loadMafiaStatus"]
    for fn in funcs:
        in_tg = fn in tg
        in_game = fn in game
        assert in_tg == in_game, (
            f"Function {fn!r} parity mismatch: TG={in_tg} Game={in_game}"
        )


def test_tg_parity_with_game_portal_studio_links_v1() -> None:
    """Both TG and Game web UI have #portalStudioLinks."""
    tg = _TG_INDEX.read_text(encoding="utf-8")
    game = _GAME_INDEX.read_text(encoding="utf-8")
    assert "portalStudioLinks" in tg, "TG missing #portalStudioLinks"
    assert "portalStudioLinks" in game, "Game web UI missing #portalStudioLinks"
