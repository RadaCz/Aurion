"""Track B slice 2 — player-feed localization.

player_feed_v1 completion items must carry a stable summary_key + structured
params (not baked English) so CS players read the feed in Czech. English stays
as a fallback field. Deterministic keys/params.
"""

from __future__ import annotations

import re
from pathlib import Path

from game.mvp.player_feed_v1 import build_player_feed

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _ev(t, payload, i="e1", tick=5):
    return {"type": t, "payload": payload, "execute_tick": tick, "id": i}


def _feed(events):
    return build_player_feed(events=events, reports_recent=[], player_id="p1",
                             owned_village_ids=["v1"], player_militia=5)


def test_build_finished_carries_key_and_params():
    feed = _feed([_ev("BUILD_FINISHED", {"village_id": "v1", "building": "barracks", "level_to": 2})])
    it = next(x for x in feed if x.get("kind") == "BUILD_FINISHED")
    assert it["summary_key"] == "feed.buildFinished"
    assert it["summary_params"] == {"building": "barracks", "level": 2}
    assert it["next_hint_key"] == "feed.hint.buildNext"
    assert it.get("summary")  # English fallback preserved


def test_train_complete_carries_key_and_params():
    feed = _feed([_ev("TRAIN_COMPLETE", {"village_id": "v1", "amount": 3, "unit": "militia"})])
    it = next(x for x in feed if x.get("kind") == "TRAIN_FINISHED")
    assert it["summary_key"] == "feed.trainComplete"
    assert it["summary_params"] == {"amount": 3, "unit": "militia"}
    assert it["next_hint_key"] == "feed.hint.trainNext"


def test_scout_result_carries_key_and_params():
    feed = _feed([_ev("SCOUT_REPORT", {"village_id": "v1", "to_x": 6, "to_y": 1,
                                       "terrain_type": "forest", "occupied_by": "npc_0"})])
    it = next(x for x in feed if x.get("kind") == "SCOUT_RESULT")
    assert it["summary_key"] == "feed.scoutResult"
    assert it["summary_params"]["x"] == 6 and it["summary_params"]["terrain"] == "forest"
    assert it["next_hint_key"] == "feed.hint.scoutOccupied"


def test_feed_keys_deterministic():
    ev = [_ev("BUILD_FINISHED", {"village_id": "v1", "building": "farm", "level_to": 1})]
    a = _feed(ev)[0]
    b = _feed(ev)[0]
    assert a["summary_key"] == b["summary_key"] and a["summary_params"] == b["summary_params"]


def test_frontend_feed_localizer_wired():
    rep = _read("js/reports.js")
    assert "function feedSummaryText" in rep and "function feedHintText" in rep
    assert "window.feedSummaryText=feedSummaryText" in rep.replace(" ", "")
    # reportItemTitle resolves summary_key; the two detail paths use the helpers
    assert "feedSummaryText(it)" in rep and "feedHintText(it)" in rep


def test_feed_i18n_parity_en_cs():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    keys = re.findall(r'"(feed\.[A-Za-z.]+)"\s*:', en)
    assert len(keys) >= 10, "expected the feed key set in en.js"
    for k in keys:
        assert f'"{k}"' in cs, f"cs.js missing feed key {k}"
