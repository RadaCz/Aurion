import copy
from game.tick import apply_tick

def test_game_tick_deterministic_sorted_players():
    s = {"schema":"game_state_v0","tick":0,"players":{"b":{"food":0},"a":{"food":2}}}
    s1 = apply_tick(copy.deepcopy(s))
    s2 = apply_tick(copy.deepcopy(s))
    assert s1 == s2
    assert s1["tick"] == 1
    assert s1["players"]["a"]["food"] == 3
    assert s1["players"]["b"]["food"] == 1
