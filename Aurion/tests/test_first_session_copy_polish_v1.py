from __future__ import annotations

from pathlib import Path

from clients.game_api.player_copy import build_last_action_player_copy
from tools.first_session_autoplayer_v1 import run_autoplayer
from tools.first_session_copy_audit_v1 import run_copy_audit, verdict_from_issues

_RAW_TOKENS = ("VILLAGE_BUILD_START", "TRAVEL_START", "MAP_ACTION", "SCOUT")


def _assert_player_copy(text: str) -> None:
    assert text.strip()
    upper = text.upper()
    for token in _RAW_TOKENS:
        assert token not in upper
    assert not text.lower().strip().endswith(" submitted")
    assert "open reports or continue advancing ticks" not in text.lower()


def test_player_copy_helper_replaces_raw_first_session_commands_v1() -> None:
    build = build_last_action_player_copy(
        action_type="VILLAGE_BUILD_START",
        existing_summary="VILLAGE_BUILD_START submitted",
        existing_next_hint="Open reports or continue advancing ticks.",
    )
    travel = build_last_action_player_copy(
        action_type="TRAVEL_START",
        existing_summary="TRAVEL_START submitted",
        existing_next_hint="Open reports or continue advancing ticks.",
    )

    assert build["schema"] == "player_action_copy_v1"
    assert travel["schema"] == "player_action_copy_v1"
    _assert_player_copy(build["summary"])
    _assert_player_copy(build["next_hint"])
    _assert_player_copy(travel["summary"])
    _assert_player_copy(travel["next_hint"])
    assert build["summary"] == "Construction started."
    assert "selected tile" in travel["summary"]


def test_first_session_autoplayer_has_polished_player_copy_v1(tmp_path: Path) -> None:
    doc = run_autoplayer(workdir=tmp_path / "wd", report_dir=tmp_path / "reports")

    assert doc["ok"] is True
    assert doc["copy_ok"] is True
    assert doc["copy_warnings"] == []
    feedback = doc["command_feedback"]
    for surface in ("after_build", "after_map_action"):
        _assert_player_copy(feedback[surface]["summary"])
        _assert_player_copy(feedback[surface]["next_hint"])


def test_first_session_copy_audit_passes_and_writes_evidence_v1(tmp_path: Path) -> None:
    doc = run_copy_audit(workdir=tmp_path / "wd", report_dir=tmp_path / "copy_reports")

    assert doc["schema"] == "first_session_copy_audit_v1"
    assert doc["ok"] is True
    assert doc["verdict"] == "FIRST_SESSION_COPY_POLISHED"
    assert doc["issues"] == []
    assert (tmp_path / "copy_reports" / "first_session_copy_audit.json").exists()
    assert (tmp_path / "copy_reports" / "first_session_copy_audit.md").exists()
    assert (tmp_path / "copy_reports" / "first_session_copy_audit.html").exists()


def test_player_copy_build_summary_is_contextual_v14() -> None:
    farm = build_last_action_player_copy(
        action_type="VILLAGE_BUILD_START",
        existing_summary="VILLAGE_BUILD_START submitted",
        existing_next_hint="Open reports or continue advancing ticks.",
        command_payload={"building": "farm"},
    )
    storage = build_last_action_player_copy(
        action_type="VILLAGE_BUILD_START",
        existing_summary="VILLAGE_BUILD_START submitted",
        existing_next_hint="Open reports or continue advancing ticks.",
        command_payload={"building": "warehouse"},
    )
    barracks = build_last_action_player_copy(
        action_type="VILLAGE_BUILD_START",
        existing_summary="VILLAGE_BUILD_START submitted",
        existing_next_hint="Open reports or continue advancing ticks.",
        command_payload={"building": "barracks"},
    )
    fallback = build_last_action_player_copy(
        action_type="VILLAGE_BUILD_START",
        existing_summary="VILLAGE_BUILD_START submitted",
        existing_next_hint="Open reports or continue advancing ticks.",
    )

    assert farm["summary"] == "Farm construction started."
    assert storage["summary"] == "Storage upgrade started."
    assert barracks["summary"] == "Barracks construction started."
    assert fallback["summary"] == "Construction started."
    for item in (farm, storage, barracks, fallback):
        _assert_player_copy(item["summary"])
        _assert_player_copy(item["next_hint"])


def test_first_session_copy_audit_verdict_logic_v1() -> None:
    assert verdict_from_issues([]) == "FIRST_SESSION_COPY_POLISHED"
    assert verdict_from_issues([{"severity": "P1"}]) == "FIRST_SESSION_COPY_NEEDS_POLISH"
