from pathlib import Path
import json

from game.mvp.daily_quests import daily_done_from_activity


def _append_jsonl(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, sort_keys=True, ensure_ascii=False) + "\n")


def test_daily_done_only_in_current_day_window(tmp_path: Path):
    wd = tmp_path / "wd"
    wd.mkdir()

    # day length = 1000 ticks
    # put events for same player in day 0 and day 1 windows
    ap = wd / "activity_events.jsonl"

    # day 0: tick 10
    _append_jsonl(ap, {"schema": "activity_event_v1", "type": "market_offer_created", "tick": 10, "player_id": "p1", "payload": {"offer_id": "o1"}})
    # day 1: tick 1010
    _append_jsonl(ap, {"schema": "activity_event_v1", "type": "market_offer_created", "tick": 1010, "player_id": "p1", "payload": {"offer_id": "o2"}})

    # create_offer daily should be true in day 0 and day 1 respectively
    assert daily_done_from_activity(str(wd), player_id="p1", day=0, kind="create_offer", day_len=1000) is True
    assert daily_done_from_activity(str(wd), player_id="p1", day=1, kind="create_offer", day_len=1000) is True

    # day 2 should be false (no events in [2000..2999])
    assert daily_done_from_activity(str(wd), player_id="p1", day=2, kind="create_offer", day_len=1000) is False

    # npc_tier1 win only counts when npc_reward_applied win,tier=1 is in the day window
    _append_jsonl(ap, {"schema": "activity_event_v1", "type": "npc_reward_applied", "tick": 2050, "player_id": "p1", "payload": {"tier": 1, "win": True}})
    assert daily_done_from_activity(str(wd), player_id="p1", day=2, kind="npc_tier1", day_len=1000) is True
    assert daily_done_from_activity(str(wd), player_id="p1", day=1, kind="npc_tier1", day_len=1000) is False
