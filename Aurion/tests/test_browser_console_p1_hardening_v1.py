from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.browser_console_p1_hardening_v1 import classify_browser_console, run_browser_console_hardening

ROOT = Path(__file__).resolve().parents[1]


def test_browser_console_p1_hardening_passes_current_ui_v1(tmp_path: Path) -> None:
    doc = run_browser_console_hardening(report_dir=tmp_path / "reports")

    assert doc["schema"] == "browser_console_p1_hardening_v1"
    assert doc["verdict"] == "BROWSER_CONSOLE_P1_HARDENED"
    assert doc["browser_console_hardening_score"] == 100
    assert doc["static_failed_steps"] == []


def test_browser_console_p1_hardening_writes_reports_v1(tmp_path: Path) -> None:
    doc = run_browser_console_hardening(report_dir=tmp_path / "reports")
    json_path = tmp_path / "reports" / "browser_console_p1_hardening_v1.json"
    md_path = tmp_path / "reports" / "browser_console_p1_hardening_v1.md"
    html_path = tmp_path / "reports" / "browser_console_p1_hardening_v1.html"

    assert json_path.exists()
    assert md_path.exists()
    assert html_path.exists()
    raw = json.loads(json_path.read_text(encoding="utf-8"))
    assert raw["verdict"] == doc["verdict"]
    assert "Aurion Browser Console P1" in md_path.read_text(encoding="utf-8")
    assert "Aurion Browser Console P1" in html_path.read_text(encoding="utf-8")


def test_browser_console_p1_hardening_required_static_steps_v1(tmp_path: Path) -> None:
    doc = run_browser_console_hardening(report_dir=tmp_path / "reports")
    by_name = {step["name"]: step for step in doc["steps"]}

    for name in (
        "web_selbox_null_guard",
        "telegram_selbox_null_guard",
        "health_endpoint_order",
        "health_legacy_fallback_only",
        "web_asset_manifest_fallback",
        "telegram_asset_manifest_fallback",
        "manifest_shape",
        "known_console_noise_patterns_absent",
    ):
        assert by_name[name]["ok"] is True, by_name[name]


def test_browser_console_p1_hardening_removes_direct_selbox_innertext_v1() -> None:
    web_map = (ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_map.js").read_text(encoding="utf-8")
    tg_map = (ROOT / "clients" / "telegram_mini_app" / "static" / "ui" / "modules" / "ui_map.js").read_text(encoding="utf-8")

    assert 'window.__AURION_$("selBox").innerText' not in web_map
    assert 'window.__AURION_$("selBox").innerText' not in tg_map
    for token in ("selBoxUnknown", "selBoxOccupied", "selBoxRating"):
        assert token in web_map
        assert token in tg_map


def test_browser_console_p1_hardening_health_order_is_api_first_v1() -> None:
    ui_core = (ROOT / "clients" / "game_api" / "web_ui" / "ui" / "ui_core_impl.js").read_text(encoding="utf-8")
    expected = "const urls = [base + '/api/game/health', base + '/api/health', base + '/health'];"

    assert expected in ui_core
    assert "const urls = [base + '/health'" not in ui_core
    assert ui_core.find("base + '/api/game/health'") < ui_core.find("base + '/api/health'") < ui_core.find("base + '/health'")


def test_browser_console_p1_hardening_fallback_asset_manifests_are_minimal_v1() -> None:
    for rel in (
        "clients/game_api/web_ui/assets/generated/manifest.json",
        "clients/telegram_mini_app/static/assets/generated/manifest.json",
    ):
        value = json.loads((ROOT / rel).read_text(encoding="utf-8"))
        assert value["schema"] == "aurion_asset_manifest_v1"
        assert value["generated"] is False
        assert value["fallback"] is True
        assert value["buildings"] == {}
        assert value["terrain"] == {}
        assert value["units"] == {}
        assert value["meta"]["categories"] == {}


def test_browser_console_p1_hardening_classification_is_fail_closed_v1() -> None:
    assert classify_browser_console(100, []) == "BROWSER_CONSOLE_P1_HARDENED"
    assert classify_browser_console(80, ["known_console_noise_patterns_absent"]) == "BROWSER_CONSOLE_P1_NEEDS_POLISH"
    assert classify_browser_console(80, ["web_selbox_null_guard"]) == "BROWSER_CONSOLE_P1_BLOCKED"
    assert classify_browser_console(60, []) == "BROWSER_CONSOLE_P1_BLOCKED"


def test_browser_console_p1_hardening_rejects_bad_base_url_v1(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        run_browser_console_hardening(report_dir=tmp_path / "reports", base_url="not-a-url")
