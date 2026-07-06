"""625 — Village UX Completion Contract: player sees all required village fields."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pytestmark = [pytest.mark.slow_io]

_UI_VILLAGE = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_village.js"
_UI_MAP = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_map.js"


def test_village_ux_all_checks_pass_v1(tmp_path: Path) -> None:
    """All village UX checks pass: resources, sections, suggested_action, after-action."""
    from tools.village_ux_completion_contract_v1 import run_contract

    doc = run_contract(workdir=tmp_path / "wd", report_path=tmp_path / "village_ux.json")

    assert (tmp_path / "village_ux.json").exists()
    assert doc.get("ok") is True, (
        f"Village UX contract failed. failed_checks={doc.get('failed_checks')}\n"
        f"checks={doc.get('checks')}"
    )
    assert doc.get("failed_checks") == [], doc.get("failed_checks")


def test_village_ux_report_has_required_fields_v1(tmp_path: Path) -> None:
    """Report schema has required top-level fields."""
    from tools.village_ux_completion_contract_v1 import run_contract

    doc = run_contract(workdir=tmp_path / "wd", report_path=tmp_path / "village_ux.json")

    raw = json.loads((tmp_path / "village_ux.json").read_text(encoding="utf-8"))
    assert raw.get("schema") == "village_ux_completion_contract_v1"
    assert str(raw.get("player_id") or ""), "player_id not set"
    assert isinstance(raw.get("checks"), list) and len(raw["checks"]) >= 3


def test_ui_village_references_finish_tick_and_resources_v1() -> None:
    """ui_village.js references finish_tick, build_queue, and resources (static)."""
    assert _UI_VILLAGE.exists()
    src = _UI_VILLAGE.read_text(encoding="utf-8")
    for term in ("finish_tick", "build_queue", "wood", "clay", "iron", "food"):
        assert term in src, f"ui_village.js missing reference to {term!r}"


def test_ui_map_references_suggested_action_v1() -> None:
    """ui_map.js references suggested_action and next_action (static)."""
    assert _UI_MAP.exists()
    src = _UI_MAP.read_text(encoding="utf-8")
    assert "suggested_action" in src, "ui_map.js missing suggested_action"
    assert "next_action" in src, "ui_map.js missing next_action"
