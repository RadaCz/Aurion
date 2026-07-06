"""EN-only copy contract (v706) — status API must not leak Czech player-facing strings."""

from __future__ import annotations

import json

import pytest

from game.mvp.player_feed_v1 import build_player_feed
from game.mvp.player_flow_v1 import build_player_flow
from game.mvp.session_flow_v1 import build_session_moment

_CZECH_MARKERS = (
    "Postav",
    "Natrénuj",
    "Vyzvedni",
    "První krev",
    "Neznámá vesnice",
    "Scout dorazil",
    "zamítnuto",
    "Stavba ",
    "Trénink ",
    "scoutni",
)


def _collect_strings(obj, out: list[str]) -> None:
    if isinstance(obj, dict):
        for v in obj.values():
            _collect_strings(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _collect_strings(v, out)
    elif isinstance(obj, str):
        out.append(obj)


def test_player_flow_english_labels():
    status = {
        "village_id": "v_001",
        "tick": 12,
        "village": {"id": "v_001", "buildings": {"crop_field": 0}, "resources": {"wood": 200}},
        "troops": {"militia": 0},
        "queues": {"build": [], "train": []},
        "economy_pressure": [],
        "player_feed": [],
        "target_deck": [],
        "quest_rail": {"active_id": "t2_build_farm", "label": "Build a Farm", "description": "Food"},
        "map_guidance": {},
    }
    pf = build_player_flow(status, player_id="p1")
    texts: list[str] = []
    _collect_strings(pf, texts)
    blob = "\n".join(texts)
    for marker in _CZECH_MARKERS:
        assert marker not in blob, f"Czech marker {marker!r} in player_flow: {blob[:400]}"


def test_player_feed_english_summaries():
    feed = build_player_feed(
        events=[
            {
                "type": "BUILD_FINISHED",
                "id": "e1",
                "execute_tick": 5,
                "payload": {"player_id": "p1", "building": "crop_field", "level_to": 1},
            },
            {
                "type": "SCOUT_REPORT",
                "id": "e2",
                "execute_tick": 6,
                "payload": {"player_id": "p1", "to_x": 5, "to_y": 0, "terrain_type": "plains"},
            },
        ],
        reports_recent=[],
        player_id="p1",
        owned_village_ids=["v_001"],
        player_militia=3,
    )
    blob = json.dumps(feed, ensure_ascii=False)
    for marker in _CZECH_MARKERS:
        assert marker not in blob, f"Czech marker {marker!r} in player_feed"


def test_session_moment_english():
    sm = build_session_moment(
        {
            "village_id": "v_001",
            "village": {"id": "v_001"},
            "troops": {"militia": 5},
            "target_deck": [{"known": True, "action_kind": "raid", "tile": {"x": 5, "y": 0}}],
            "quest_rail": {},
        },
        [{"kind": "SCOUT_RESULT", "status": "completed", "tick": 1}],
        10,
        available_actions=[{"id": "target_raid", "enabled": True}],
    )
    blob = json.dumps(sm, ensure_ascii=False)
    for marker in ("První krev", "Pošli průzkumníka", "Velitelstvo"):
        assert marker not in blob


def test_play_html_en_default_with_cs_switch():
    # EN remains the DEFAULT player copy; the CS catalog + a switcher are additionally available
    # (C7.2 KROK A). The status API copy itself stays English (asserted by the tests above).
    from tests.play_client_src import current_version, play_html

    html = play_html()
    assert "i18n/cs.js" in html
    assert "locale-switch-cs" in html
    assert "play-uix.css" in html
    version = current_version()
    assert f"?v={version}" in html
