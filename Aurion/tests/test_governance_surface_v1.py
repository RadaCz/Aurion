"""governance_surface_v1 tests (Sprint H)."""

from __future__ import annotations

import pytest

from game.mvp.governance_surface_v1 import build_governance_surface


def test_governance_hidden_before_act3_without_buff():
    g = build_governance_surface(content_arc={"act": 1}, dao_proposals_count=3)
    assert g["schema"] == "governance_surface_v1"
    assert g["visible"] is False


def test_governance_season_buff_vote_visible_act2():
    sbv = {
        "visible": True,
        "featured": {
            "proposal_id": "P1-SEASON-BUFF",
            "title": "Hlasuj",
            "buff_summary": "+6 surovin/tick",
            "can_vote": True,
            "votes_yes": 0,
            "votes_no": 0,
        },
    }
    g = build_governance_surface(content_arc={"act": 2}, season_buff_vote=sbv)
    assert g["visible"] is True
    assert g["season_buff_vote"] is not None
    assert any(c.get("kind") == "dao_vote" for c in g["chips"])


def test_governance_pvp_flag(monkeypatch):
    monkeypatch.setenv("AURION_PVP_EXPERIMENT", "1")
    g = build_governance_surface(content_arc={"act": 3}, dao_proposals_count=0)
    assert any(c.get("kind") == "pvp" for c in g["chips"])
