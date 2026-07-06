"""v666 open-alpha evidence — archived milestone, not current VERSION.txt."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_v666_phase_complete_report_archived():
    doc = _read("reports/releases/OPEN_ALPHA_PHASES_COMPLETE_V666.md")
    assert "OPEN_ALPHA_PHASES_AUTOMATED_COMPLETE" in doc


def test_v666_human_playtest_packet_archived():
    doc = _read("reports/playtests/HUMAN_PLAYTEST_5P_V666.md")
    assert "does not claim human pass" in doc.lower() or "not yet executed" in doc.lower()


def test_v666_version_snapshot_in_archive():
    assert (ROOT / "versions/archive/AURION_VERSION_V666.txt").is_file()


def test_market_routes_extracted_from_service():
    for mod in (
        "clients/game_api/market_read_route.py",
        "clients/game_api/market_api_route.py",
        "clients/game_api/market_session_route.py",
        "clients/game_api/quick_actions_route.py",
        "clients/game_api/player_flow_route.py",
    ):
        assert (ROOT / mod).is_file(), mod
