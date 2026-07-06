# DEPRECATED: legacy scratch (use game/mvp). See game/README.md

"""
Minimal deterministic game state for future Travian-like.

state.json schema v0:
  {
    "schema": "game_state_v0",
    "tick": 0,
    "players": {
      "<id>": {"gold": 0, "food": 0}
    }
  }
"""
import json, os

def new_state():
    return {"schema":"game_state_v0","tick":0,"players":{}}

def load(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def save(path, state):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=True)
