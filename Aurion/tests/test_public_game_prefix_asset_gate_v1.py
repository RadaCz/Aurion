from __future__ import annotations

import json
from pathlib import Path

from tools.local_reverse_proxy_v1 import GAME, PORTAL, route
from tools.public_game_prefix_asset_gate_v1 import classify_public_game_prefix_assets, run_public_game_prefix_asset_gate


def test_public_game_prefix_asset_gate_passes_current_ui_v1(tmp_path: Path) -> None:
    doc = run_public_game_prefix_asset_gate(report_dir=tmp_path / "reports")

    assert doc["schema"] == "public_game_prefix_asset_gate_v1"
    assert doc["verdict"] == "PUBLIC_GAME_PREFIX_ASSETS_PASS"
    assert doc["public_game_prefix_asset_score"] == 100
    assert doc["static_failed_steps"] == []


def test_public_game_prefix_asset_gate_writes_reports_v1(tmp_path: Path) -> None:
    doc = run_public_game_prefix_asset_gate(report_dir=tmp_path / "reports")
    json_path = tmp_path / "reports" / "public_game_prefix_asset_gate_v1.json"
    md_path = tmp_path / "reports" / "public_game_prefix_asset_gate_v1.md"
    html_path = tmp_path / "reports" / "public_game_prefix_asset_gate_v1.html"

    assert json_path.exists()
    assert md_path.exists()
    assert html_path.exists()
    raw = json.loads(json_path.read_text(encoding="utf-8"))
    assert raw["verdict"] == doc["verdict"]
    assert "Public Game Prefix Asset" in md_path.read_text(encoding="utf-8")
    assert "Public Game Prefix Asset" in html_path.read_text(encoding="utf-8")


def test_public_game_prefix_asset_gate_required_steps_v1(tmp_path: Path) -> None:
    doc = run_public_game_prefix_asset_gate(report_dir=tmp_path / "reports")
    by_name = {step["name"]: step for step in doc["steps"]}

    for name in (
        "stage_shell_relative_script",
        "stage_shell_no_root_absolute_script",
        "stage_shell_file_exists",
        "web_manifest_relative_fetch",
        "telegram_manifest_relative_fetch",
        "no_root_absolute_manifest_fetch",
        "fallback_manifests_exist",
        "proxy_game_asset_route_contract",
        "proxy_root_asset_route_known_portal",
        "console_404_patterns_guarded",
    ):
        assert by_name[name]["ok"] is True, by_name[name]


def test_public_game_prefix_asset_classification_is_fail_closed_v1() -> None:
    assert classify_public_game_prefix_assets(100, []) == "PUBLIC_GAME_PREFIX_ASSETS_PASS"
    assert classify_public_game_prefix_assets(88, ["telegram_manifest_relative_fetch"]) == "PUBLIC_GAME_PREFIX_ASSETS_NEEDS_POLISH"
    assert classify_public_game_prefix_assets(88, ["stage_shell_no_root_absolute_script"]) == "PUBLIC_GAME_PREFIX_ASSETS_BLOCKED"
    assert classify_public_game_prefix_assets(60, []) == "PUBLIC_GAME_PREFIX_ASSETS_BLOCKED"


def test_public_game_prefix_route_contract_documents_why_relative_paths_matter_v1() -> None:
    assert route("/game/ui/modules/ui_stage_shell_v26.js") == (GAME, "/ui/modules/ui_stage_shell_v26.js")
    assert route("/game/assets/generated/manifest.json") == (GAME, "/assets/generated/manifest.json")
    assert route("/ui/modules/ui_stage_shell_v26.js")[0] == PORTAL
    assert route("/assets/generated/manifest.json")[0] == PORTAL
