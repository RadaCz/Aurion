"""Combat loop depth (v650): raid commits the real multi-unit army; RAID_RESULT shows loot/losses/survivors."""

from clients.game_api.quick_raid import resolve_raid_troops
from game.mvp.player_feed_v1 import build_player_feed


def test_default_raid_sends_whole_army_militia_and_archer():
    v = {"troops": {"militia": 7, "archer": 3, "scout": 2}}
    troops = resolve_raid_troops(v, {})
    assert troops == {"militia": 7, "archer": 3}  # scouts are recon, not committed


def test_requested_counts_clamped_per_unit():
    v = {"troops": {"militia": 7, "archer": 3}}
    assert resolve_raid_troops(v, {"militia": 2, "archer": 10}) == {"militia": 2, "archer": 3}


def test_empty_garrison_is_well_formed_but_minimal():
    assert resolve_raid_troops({"troops": {}}, {}) == {"militia": 1}


def test_raid_result_feed_shows_loot_losses_survivors():
    reports = [{
        "kind": "battle", "attacker_id": "p1", "winner": "ATTACKER",
        "loot_total": 35, "resolve_tick": 22, "id": "b1",
        "attacker_losses": {"militia": 1},
        "survivors": {"militia": 6, "archer": 3},
    }]
    feed = build_player_feed(events=[], reports_recent=reports, player_id="p1", owned_village_ids=["v_001"])
    raid = next(it for it in feed if it["kind"] == "RAID_RESULT")
    assert "victory" in raid["summary"]
    assert "losses 1 militia" in raid["summary"]
    assert "survived" in raid["summary"] and "6 militia" in raid["summary"]
    assert "stronger" in raid["next_hint"]  # win -> escalate


def test_loss_feed_hint_says_train_more():
    reports = [{"kind": "battle", "attacker_id": "p1", "winner": "DEFENDER",
                "loot_total": 0, "resolve_tick": 30, "id": "b2", "attacker_losses": {"militia": 3}}]
    feed = build_player_feed(events=[], reports_recent=reports, player_id="p1", owned_village_ids=["v_001"])
    raid = next(it for it in feed if it["kind"] == "RAID_RESULT")
    assert "defeat" in raid["summary"]
    assert "Train more" in raid["next_hint"]
