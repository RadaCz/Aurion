"""Contract test for command_inventory_contract_v1."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_command_inventory_core_commands_covered_v1(tmp_path: Path) -> None:
    """All core game commands are referenced in the test suite."""
    from tools.command_inventory_contract_v1 import run_inventory, CORE_COMMANDS

    report_path = tmp_path / "command_inventory_contract_v1.json"
    doc = run_inventory(report_path)

    assert report_path.exists(), "Report was not written"
    raw = json.loads(report_path.read_text(encoding="utf-8"))
    assert raw.get("schema") == "command_inventory_contract_v1"

    assert raw["total_commands"] >= len(CORE_COMMANDS), (
        f"Fewer commands found ({raw['total_commands']}) than core list ({len(CORE_COMMANDS)})"
    )

    uncovered = doc.get("uncovered_core") or []
    assert uncovered == [], (
        f"Core game commands have no test coverage: {uncovered}\n"
        "Add tests that exercise these command types."
    )
    assert doc.get("ok") is True
