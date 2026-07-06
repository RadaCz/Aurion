"""Target deck fun cards (Fun Sprint 1): read-only enticing metadata."""

from game.mvp.target_deck_v1 import build_target_deck

_LEGACY_KEYS = {"id", "kind", "label", "tile", "risk", "recommended_troops",
                "possible_reward", "known", "action_kind", "action"}
_FUN_KEYS = {"fun_rank", "reward_preview", "decision_type", "headline", "stakes", "target_flavor"}


def _deck(**kw):
    cands = kw.pop("cands", [{"id": "npc_village_0", "owner_id": "npc_0", "x": 5, "y": 0,
                              "troops": {"militia": 2}, "resources": {"wood": 100, "iron": 40}}])
    scouted = kw["scouted"] if "scouted" in kw else ["5,0"]
    return build_target_deck(candidates=cands, player_militia=kw.get("militia", 6),
                             scouted_xy=set(scouted), home_xy=(0, 0))


def test_legacy_keys_preserved():
    t = _deck()[0]
    assert _LEGACY_KEYS <= set(t.keys())


def test_fun_metadata_present_on_scouted_weak_camp():
    t = _deck()[0]
    assert _FUN_KEYS <= set(t.keys())
    assert t["decision_type"] == "safe"
    assert t["fun_rank"] == "first_blood"
    assert t["headline"]
    assert t["stakes"]["risk_text"] and t["stakes"]["reward_text"]


def test_unscouted_target_is_unknown_decision():
    t = _deck(scouted=[])[0]
    assert t["decision_type"] == "unknown"
    assert t["known"] is False
