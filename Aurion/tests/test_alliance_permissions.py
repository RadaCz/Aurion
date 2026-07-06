"""Test alliance governance permissions (KROK 18)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.alliances import AllianceError, create_alliance, join_alliance, kick_member, rename_alliance, transfer_leadership, load_alliances
from game.mvp.tick_runner import init_workdir
from game.mvp.activity import _tail_lines, _activity_path


@pytest.fixture
def workdir(tmp_path):
    """Deterministic workdir for test."""
    wd = tmp_path / "test_alliance_permissions"
    wd.mkdir(parents=True, exist_ok=True)
    return wd


def test_alliance_governance_permissions(workdir):
    """Test that non-leader cannot perform governance operations."""
    init_workdir(str(workdir), seed=42, season_length_ticks=1000)

    p1 = "test_leader"
    p2 = "test_member"
    p3 = "test_member2"

    # Create alliance with p1 as leader
    result = create_alliance(str(workdir), player_id=p1, tag="TEST", name="Test Alliance")
    assert result.get("ok") is True

    # p2 joins
    result = join_alliance(str(workdir), player_id=p2, tag="TEST")
    assert result.get("ok") is True

    # p3 joins
    result = join_alliance(str(workdir), player_id=p3, tag="TEST")
    assert result.get("ok") is True

    # Test 1: Non-leader cannot kick
    try:
        kick_member(str(workdir), actor_id=p2, member_id=p3)
        assert False, "Non-leader should not be able to kick"
    except AllianceError as e:
        assert "forbidden" in str(e).lower() or "forbidden" in str(type(e).__name__).lower()

    # Test 2: Leader can kick
    result = kick_member(str(workdir), actor_id=p1, member_id=p3)
    assert result.get("ok") is True
    assert result.get("member_id") == p3

    # Verify p3 is removed
    alliances = load_alliances(str(workdir))
    members = ((alliances.get("alliances") or {}).get("TEST") or {}).get("members") or []
    assert p3 not in members, "p3 should be removed from alliance"

    # Verify event was logged
    events_path = _activity_path(str(workdir))
    if events_path.exists():
        lines = _tail_lines(events_path, max_bytes=100_000)
        found_kick = False
        for line in reversed(lines[-50:]):
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
                if isinstance(ev, dict) and ev.get("type") == "alliance_member_kicked":
                    payload = ev.get("payload") or {}
                    if payload.get("tag") == "TEST" and payload.get("member_id") == p3:
                        found_kick = True
                        break
            except (json.JSONDecodeError, ValueError, TypeError):
                continue
        assert found_kick, "alliance_member_kicked event should be logged"

    # Test 3: Non-leader cannot rename
    try:
        rename_alliance(str(workdir), actor_id=p2, new_name="Renamed Alliance")
        assert False, "Non-leader should not be able to rename"
    except AllianceError as e:
        assert "forbidden" in str(e).lower() or "forbidden" in str(type(e).__name__).lower()

    # Test 4: Leader can rename
    result = rename_alliance(str(workdir), actor_id=p1, new_name="Renamed Alliance")
    assert result.get("ok") is True
    assert result.get("name") == "Renamed Alliance"

    # Verify name changed
    alliances = load_alliances(str(workdir))
    alliance = (alliances.get("alliances") or {}).get("TEST")
    assert alliance.get("name") == "Renamed Alliance", "Alliance name should be updated"

    # Test 5: Non-leader cannot transfer leadership
    try:
        transfer_leadership(str(workdir), actor_id=p2, new_leader_id=p1)
        assert False, "Non-leader should not be able to transfer leadership"
    except AllianceError as e:
        assert "forbidden" in str(e).lower() or "forbidden" in str(type(e).__name__).lower()

    # Test 6: Leader can transfer leadership
    result = transfer_leadership(str(workdir), actor_id=p1, new_leader_id=p2)
    assert result.get("ok") is True
    assert result.get("new_leader_id") == p2

    # Verify roles changed
    alliances = load_alliances(str(workdir))
    alliance = (alliances.get("alliances") or {}).get("TEST")
    roles = alliance.get("roles") or {}
    assert roles.get(p1) == "member", "p1 should be member after transfer"
    assert roles.get(p2) == "leader", "p2 should be leader after transfer"

    # Test 7: New leader (p2) can now perform governance
    result = rename_alliance(str(workdir), actor_id=p2, new_name="Final Name")
    assert result.get("ok") is True

    # Test 8: Old leader (p1) cannot perform governance
    try:
        kick_member(str(workdir), actor_id=p1, member_id=p2)
        assert False, "Former leader should not be able to kick"
    except AllianceError as e:
        assert "forbidden" in str(e).lower() or "forbidden" in str(type(e).__name__).lower()
