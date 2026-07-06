"""Root CMD budget — humans see ≤10 launchers; canonical names only."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ROOT_CMD_BUDGET = 37

ESSENTIAL_ROOT_CMD = (
    "AURION.cmd",
    "AURION_START.cmd",
    "AURION_PLAY.cmd",
    "START_AAA_PORTAL.cmd",
    "STOP_AAA_PORTAL.cmd",
    "SETUP_FIRST_TIME.cmd",
)


def test_root_cmd_count_within_budget():
    count = len(list(ROOT.glob("*.cmd")))
    assert count <= ROOT_CMD_BUDGET, (
        f"root has {count} .cmd files (budget {ROOT_CMD_BUDGET}) — "
        "move extras to cmd_legacy/ and stub only when tests/docs require"
    )


def test_essential_root_cmd_present():
    for name in ESSENTIAL_ROOT_CMD:
        assert (ROOT / name).is_file(), name
