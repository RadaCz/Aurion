"""627 — Export Proof Explanation Contract: proofs are human-understandable."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pytestmark = [pytest.mark.slow_io]

_PORTAL_INDEX = ROOT / "aurion_web" / "index.html"
_PORTAL_PROOFS = ROOT / "aurion_web" / "status" / "proofs.html"
_WEB_INDEX = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
_TG_INDEX = ROOT / "clients" / "telegram_mini_app" / "static" / "index.html"
_WEB_REPORTS = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_reports.js"
_TG_REPORTS = ROOT / "clients" / "telegram_mini_app" / "static" / "ui" / "modules" / "ui_reports.js"
_WEB_MAP = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_map.js"
_TG_MAP = ROOT / "clients" / "telegram_mini_app" / "static" / "ui" / "modules" / "ui_map.js"
_STUDIO_RECEIPT = ROOT / "studio" / "ui" / "receipt.html"


def test_export_proof_explanation_all_checks_pass_v1(tmp_path: Path) -> None:
    """All export proof explanation checks pass."""
    from tools.export_proof_explanation_contract_v1 import run_contract

    doc = run_contract(workdir=tmp_path / "wd", report_path=tmp_path / "ep.json")

    assert (tmp_path / "ep.json").exists()
    assert doc.get("ok") is True, (
        f"Export proof explanation contract failed. failed_checks={doc.get('failed_checks')}\n"
        f"checks={doc.get('checks')}"
    )
    assert doc.get("failed_checks") == [], doc.get("failed_checks")


def test_export_proof_report_schema_v1(tmp_path: Path) -> None:
    """Report has correct schema and required fields."""
    from tools.export_proof_explanation_contract_v1 import run_contract

    run_contract(workdir=tmp_path / "wd", report_path=tmp_path / "ep.json")

    raw = json.loads((tmp_path / "ep.json").read_text(encoding="utf-8"))
    assert raw.get("schema") == "export_proof_explanation_contract_v1"
    assert isinstance(raw.get("checks"), list) and len(raw["checks"]) >= 7


def test_portal_index_has_proofs_section_v1() -> None:
    """Portal landing index.html has #proofsSection with Game Export Proof."""
    assert _PORTAL_INDEX.exists(), f"portal index.html not found: {_PORTAL_INDEX}"
    src = _PORTAL_INDEX.read_text(encoding="utf-8")
    assert 'id="proofsSection"' in src, "portal index.html missing #proofsSection"
    assert "Game Export Proof" in src, "portal index.html missing 'Game Export Proof' text"
    assert "Proof Hub" in src, "portal index.html missing 'Proof Hub' link"


def test_portal_proof_hub_page_exists_v1() -> None:
    """aurion_web/status/proofs.html exists and has required anchors."""
    assert _PORTAL_PROOFS.exists(), f"proofs.html not found: {_PORTAL_PROOFS}"
    src = _PORTAL_PROOFS.read_text(encoding="utf-8")
    assert "Proof Hub" in src, "proofs.html missing 'Proof Hub' heading"
    assert "/api/game/export" in src, "proofs.html missing game export fetch"
    assert "bundle_sha256" in src or "sha256" in src, "proofs.html missing sha256 reference"


def test_web_ui_has_export_proof_panel_v1() -> None:
    """Web UI index.html contains #exportProofPanel DOM element."""
    assert _WEB_INDEX.exists()
    assert 'id="exportProofPanel"' in _WEB_INDEX.read_text(encoding="utf-8"), \
        "#exportProofPanel missing from web UI index.html"


def test_telegram_ui_has_export_proof_panel_v1() -> None:
    """Telegram index.html contains #exportProofPanel DOM element."""
    assert _TG_INDEX.exists()
    assert 'id="exportProofPanel"' in _TG_INDEX.read_text(encoding="utf-8"), \
        "#exportProofPanel missing from Telegram index.html"


def test_web_ui_reports_has_load_export_proof_v1() -> None:
    """Web ui_reports.js defines loadExportProof and fetches /api/game/export."""
    assert _WEB_REPORTS.exists()
    src = _WEB_REPORTS.read_text(encoding="utf-8")
    assert "loadExportProof" in src, "loadExportProof missing from web ui_reports.js"
    assert "/api/game/export" in src, "/api/game/export missing from web ui_reports.js"
    assert "exportProofPanel" in src, "exportProofPanel missing from web ui_reports.js"
    assert "game_export_response_v1" in src, "schema check missing from web ui_reports.js"


def test_telegram_ui_reports_has_load_export_proof_v1() -> None:
    """Telegram ui_reports.js defines loadExportProof symmetrically."""
    assert _TG_REPORTS.exists()
    src = _TG_REPORTS.read_text(encoding="utf-8")
    assert "loadExportProof" in src, "loadExportProof missing from TG ui_reports.js"
    assert "/api/game/export" in src, "/api/game/export missing from TG ui_reports.js"


def test_ui_map_exposes_show_export_proof_v1() -> None:
    """Both ui_map.js files expose __ui_map_showExportProof hook."""
    for path, label in ((_WEB_MAP, "web"), (_TG_MAP, "TG")):
        assert path.exists(), f"{label} ui_map.js not found"
        src = path.read_text(encoding="utf-8")
        assert "__ui_map_showExportProof" in src, f"__ui_map_showExportProof missing from {label} ui_map.js"
        assert "loadExportProof" in src, f"loadExportProof not referenced in {label} ui_map.js"


def test_studio_receipt_has_game_export_proof_link_v1() -> None:
    """Studio receipt.html has #gameExportProofCard linking to game export."""
    assert _STUDIO_RECEIPT.exists()
    src = _STUDIO_RECEIPT.read_text(encoding="utf-8")
    assert 'id="gameExportProofCard"' in src, "#gameExportProofCard missing from studio receipt.html"
    assert "api/game/export" in src, "game export link missing from studio receipt.html"
