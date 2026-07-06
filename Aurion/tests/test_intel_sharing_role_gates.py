from __future__ import annotations
import pytest

pytestmark = [pytest.mark.gate]

from game.mvp.intel_sharing import compute_visible_sets

def test_intel_sharing_recipient_role_gate_blocks_member() -> None:
    players_doc = {
        "schema": "players_v0",
        "players": {
            "alice": {"id": "alice", "seen_tiles": ["2,0"], "scanned_tiles": ["2,0"]},
            "bob": {"id": "bob", "seen_tiles": [], "scanned_tiles": []},
        },
    }
    alliances_doc = {
        "schema": "alliances_v0",
        "alliances": {
            "ALP": {
                "name": "Alpha",
                "members": ["alice", "bob"],
                "roles": {"alice": "leader", "bob": "member"},
            }
        },
        "member_of": {"alice": "ALP", "bob": "ALP"},
    }
    cfg = {
        "intel": {
            "share_alliance_scans": True,
            "share_requires_roles": ["leader"],
            "share_visible_to_roles": ["leader"],
        }
    }

    seen_b, scanned_b = compute_visible_sets(
        player_id="bob",
        players_doc=players_doc,
        alliances_doc=alliances_doc,
        world_config=cfg,
    )

    assert "2,0" not in seen_b
    assert "2,0" not in scanned_b
