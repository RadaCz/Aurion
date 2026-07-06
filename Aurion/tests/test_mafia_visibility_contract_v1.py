"""626 — Mafia Visibility Contract: player sees well-formed mafia ops response."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json

pytestmark = [pytest.mark.slow_io]

_WEB_REPORTS = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_reports.js"
_WEB_MAP = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_map.js"
_WEB_INDEX = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
_TG_REPORTS = ROOT / "clients" / "telegram_mini_app" / "static" / "ui" / "modules" / "ui_reports.js"
_TG_MAP = ROOT / "clients" / "telegram_mini_app" / "static" / "ui" / "modules" / "ui_map.js"
_TG_INDEX = ROOT / "clients" / "telegram_mini_app" / "static" / "index.html"

_REQUIRED_FIELDS = {"schema", "player_id", "tick", "ops"}
_PLAYER = "p_mafia_626"


@pytest.fixture(scope="module")
def _game_server(tmp_path_factory):
    from game.mvp.tick_runner import init_workdir

    workdir = tmp_path_factory.mktemp("mafia626_wd")
    init_workdir(str(workdir), seed=1, season_length_ticks=1000)

    with start_game_api_server(workdir=str(workdir)) as (httpd, port):
        yield port, workdir


def test_mafia_visibility_all_checks_pass_v1(tmp_path: Path) -> None:
    """All mafia visibility checks pass: schema, player_id, tick, ops."""
    from tools.mafia_visibility_contract_v1 import run_contract

    doc = run_contract(workdir=tmp_path / "wd", report_path=tmp_path / "mafia_vis.json")

    assert (tmp_path / "mafia_vis.json").exists()
    assert doc.get("ok") is True, (
        f"Mafia visibility contract failed. failed_checks={doc.get('failed_checks')}\n"
        f"checks={doc.get('checks')}"
    )
    assert doc.get("failed_checks") == [], doc.get("failed_checks")


def test_mafia_visibility_report_schema_v1(tmp_path: Path) -> None:
    """Report has required schema field and player_id."""
    from tools.mafia_visibility_contract_v1 import run_contract

    run_contract(workdir=tmp_path / "wd", report_path=tmp_path / "mafia_vis.json")

    raw = json.loads((tmp_path / "mafia_vis.json").read_text(encoding="utf-8"))
    assert raw.get("schema") == "mafia_visibility_contract_v1"
    assert str(raw.get("player_id") or ""), "player_id not set in report"
    assert isinstance(raw.get("checks"), list) and len(raw["checks"]) >= 5


def test_mafia_endpoint_returns_required_fields_v1(_game_server) -> None:
    """GET /api/game/mafia returns schema, player_id, tick, ops."""
    port, workdir = _game_server

    http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={
        "client": "mafia_test_626", "scan_radius": 2, "version": "v626",
        "player_id": _PLAYER,
    })

    from tests._helpers.vs1 import ensure_vs1_contract_surfaces

    ensure_vs1_contract_surfaces(str(workdir), "mafia")

    st, obj, _ = http_json("127.0.0.1", port, "GET", f"/api/game/mafia?player_id={_PLAYER}")
    assert st == 200, f"mafia returned {st}: {obj}"
    assert isinstance(obj, dict)

    missing = _REQUIRED_FIELDS - set(obj.keys())
    assert not missing, f"response missing required fields: {missing}"
    assert obj.get("schema") == "mafia_ops_v0", f"wrong schema: {obj.get('schema')!r}"
    assert str(obj.get("player_id") or "") == _PLAYER
    assert isinstance(obj.get("tick"), int) and obj["tick"] >= 0
    assert isinstance(obj.get("ops"), list)


def test_mafia_endpoint_missing_player_returns_400_v1(_game_server) -> None:
    """GET /api/game/mafia without player_id returns 400."""
    port, workdir = _game_server
    from tests._helpers.vs1 import ensure_vs1_contract_surfaces

    ensure_vs1_contract_surfaces(str(workdir), "mafia")
    st, obj, _ = http_json("127.0.0.1", port, "GET", "/api/game/mafia")
    assert st == 400, f"expected 400, got {st}: {obj}"


def test_web_ui_has_mafia_status_panel_dom_v1() -> None:
    """Web UI index.html contains #mafiaStatusPanel DOM element."""
    assert _WEB_INDEX.exists()
    src = _WEB_INDEX.read_text(encoding="utf-8")
    assert 'id="mafiaStatusPanel"' in src, "#mafiaStatusPanel DOM element missing from web UI index.html"


def test_telegram_ui_has_mafia_status_panel_dom_v1() -> None:
    """Telegram index.html contains #mafiaStatusPanel DOM element."""
    assert _TG_INDEX.exists()
    src = _TG_INDEX.read_text(encoding="utf-8")
    assert 'id="mafiaStatusPanel"' in src, "#mafiaStatusPanel DOM element missing from Telegram index.html"


def test_web_ui_reports_has_load_mafia_status_v1() -> None:
    """Web ui_reports.js defines loadMafiaStatus and fetches /api/game/mafia."""
    assert _WEB_REPORTS.exists()
    src = _WEB_REPORTS.read_text(encoding="utf-8")
    assert "loadMafiaStatus" in src, "loadMafiaStatus missing from web ui_reports.js"
    assert "/api/game/mafia" in src, "/api/game/mafia fetch missing from web ui_reports.js"
    assert "mafiaStatusPanel" in src, "mafiaStatusPanel reference missing from web ui_reports.js"


def test_telegram_ui_wires_mafia_status_v1() -> None:
    """Telegram ui_reports.js + ui_map.js have symmetric mafia wiring."""
    assert _TG_REPORTS.exists()
    assert _TG_MAP.exists()

    reports = _TG_REPORTS.read_text(encoding="utf-8")
    ui_map = _TG_MAP.read_text(encoding="utf-8")

    assert "loadMafiaStatus" in reports, "loadMafiaStatus missing from TG ui_reports.js"
    assert "/api/game/mafia" in reports, "/api/game/mafia missing from TG ui_reports.js"
    assert "__ui_map_showMafiaStatus" in ui_map, "__ui_map_showMafiaStatus missing from TG ui_map.js"


def test_web_ui_map_exposes_show_mafia_status_v1() -> None:
    """Web ui_map.js exposes __ui_map_showMafiaStatus that calls loadMafiaStatus."""
    assert _WEB_MAP.exists()
    src = _WEB_MAP.read_text(encoding="utf-8")
    assert "__ui_map_showMafiaStatus" in src, "__ui_map_showMafiaStatus missing from web ui_map.js"
    assert "loadMafiaStatus" in src, "loadMafiaStatus not referenced in web ui_map.js"
