"""First blood reward (Fun Sprint 1): deterministic, idempotent, flag-gated."""

import json

from game.mvp.first_blood_reward_v1 import build_first_blood_reward, apply_first_blood_reward_if_needed


def test_build_first_blood_reward_is_deterministic():
    a = build_first_blood_reward("p1", "npc_village_0", 42)
    b = build_first_blood_reward("p1", "npc_village_0", 42)
    assert a == b
    assert a["schema"] == "first_blood_reward_v1"
    assert a["hero_xp"] > 0
    assert a["resources"]


def test_apply_is_noop_when_disabled(tmp_path, monkeypatch):
    monkeypatch.delenv("AURION_FIRST_BLOOD_REWARD", raising=False)
    rep = {"schema": "battle_report_v1", "winner": "ATTACKER", "to": "npc_village_0",
           "attacker_id": "p1", "event_id": "e1", "tick": 5}
    out = apply_first_blood_reward_if_needed(str(tmp_path), rep)
    assert "first_blood" not in out


def test_apply_idempotent_when_enabled(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_FIRST_BLOOD_REWARD", "1")
    wd = tmp_path / "w"
    wd.mkdir()
    (wd / "player_stats.json").write_text(
        '{"schema":"player_stats_v0","players":{"p1":{"npc_tier1_wins":1}}}', encoding="utf-8")
    (wd / "villages.json").write_text(
        '{"villages":{"v1":{"owner_id":"p1","resources":{"wood":0,"iron":0}}}}', encoding="utf-8")
    rep = {"schema": "battle_report_v1", "winner": "ATTACKER", "to": "npc_village_0",
           "attacker_id": "p1", "event_id": "e1", "tick": 5, "loot": {"wood": 5}}
    r1 = apply_first_blood_reward_if_needed(str(wd), dict(rep))
    assert r1.get("first_blood")
    wood_after_first = json.loads((wd / "villages.json").read_text())["villages"]["v1"]["resources"]["wood"]
    r2 = apply_first_blood_reward_if_needed(str(wd), dict(rep))
    wood_after_second = json.loads((wd / "villages.json").read_text())["villages"]["v1"]["resources"]["wood"]
    assert wood_after_second == wood_after_first
