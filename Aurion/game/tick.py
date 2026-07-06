# DEPRECATED: legacy scratch (use game/mvp). See game/README.md

"""
Deterministic tick engine (skeleton).

Rules (v0):
- tick += 1
- each player gains +1 food per tick
- no randomness, no time
"""
def apply_tick(state):
    state = dict(state)
    state["tick"] = int(state.get("tick", 0)) + 1
    players = dict(state.get("players", {}))
    for pid in sorted(players.keys()):
        p = dict(players[pid])
        p["food"] = int(p.get("food", 0)) + 1
        players[pid] = p
    state["players"] = players
    return state
