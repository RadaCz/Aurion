"""VS1 combat-first quest chain loads and skips territory grind."""

from __future__ import annotations

import json
from pathlib import Path

from game.mvp.quests_v1 import _load_quest_defs, resolve_player_questline

ROOT = Path(__file__).resolve().parents[1]
VS1 = ROOT / "game" / "content" / "quests" / "tutorial_questline_vs1.json"


def test_vs1_questline_file_exists():
    assert VS1.is_file()


def test_vs1_chain_combat_before_territory():
    qdefs = _load_quest_defs(questline="tutorial_vs1")
    ids = [q["id"] for q in qdefs]
    assert ids.index("t2_train_militia") < ids.index("t2_npc_win")
    assert "t2_claim_first_tile" not in ids
    assert "t2_claim_five_tiles" not in ids


def test_vs1_train_three_militia():
    qdefs = _load_quest_defs(questline="tutorial_vs1")
    train = next(q for q in qdefs if q["id"] == "t2_train_militia")
    assert train["complete_when"]["gte"] == 3


def test_resolve_player_questline_vs1_when_enabled(tmp_path):
    wc = {"vertical_slice": {"enabled": True, "profile": "vs1"}}
    (tmp_path / "world_config.json").write_text(json.dumps(wc), encoding="utf-8")
    assert resolve_player_questline(str(tmp_path)) == "tutorial_vs1"
