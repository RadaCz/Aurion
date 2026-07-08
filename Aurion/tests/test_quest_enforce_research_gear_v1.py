"""Enforce the research + craft/equip golden-path steps (Brief D).

RESEARCH_COMPLETED: at least one finished research node (village.research_done).
GEAR_EQUIPPED: villagers armed with crafted gear (village.militia_gear) — equip
does NOT change troop counts, so TROOP_COUNT of a role unit stays 0; this gates
the craft->equip step. Read-only state eval.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.determinism]

from game.mvp.quests_v1 import _compute_progress, _eval_complete

ROOT = Path(__file__).resolve().parents[1]


def _kw(v):
    return dict(owned=("v_001", v), npc_tier1_wins=0, market_created=0,
               market_accepted=0, is_alliance_member=False, workdir=None, player_id="p1")


def test_research_completed():
    assert _eval_complete({"type": "RESEARCH_COMPLETED", "gte": 1}, **_kw({"research_done": ["archery"]})) is True
    assert _eval_complete({"type": "RESEARCH_COMPLETED", "gte": 1}, **_kw({"research_done": []})) is False
    prog = _compute_progress({"type": "RESEARCH_COMPLETED", "gte": 1}, **_kw({"research_done": ["a", "b"]}))
    assert prog == {"have": 2, "need": 1}


def test_gear_equipped():
    v = {"militia_gear": {"unitgear/spear_t1": 2, "unitgear/bow_t1": 1}}
    assert _eval_complete({"type": "GEAR_EQUIPPED", "gte": 1}, **_kw(v)) is True
    assert _compute_progress({"type": "GEAR_EQUIPPED", "gte": 1}, **_kw(v)) == {"have": 3, "need": 1}
    # no gear equipped -> not done (this is why TROOP_COUNT can't gate it)
    assert _eval_complete({"type": "GEAR_EQUIPPED", "gte": 1}, **_kw({"troops": {"militia": 5}})) is False


def test_golden_path_has_research_and_gear_steps():
    d = json.loads((ROOT / "game/content/quests/tutorial_questline_vs1.json").read_text(encoding="utf-8"))
    quests = d["questlines"]["tutorial_vs1"]["quests"]
    types = {(q.get("complete_when") or {}).get("type") for q in quests}
    assert "RESEARCH_COMPLETED" in types and "GEAR_EQUIPPED" in types
    en = (ROOT / "aurion_web/i18n/en.js").read_text(encoding="utf-8")
    cs = (ROOT / "aurion_web/i18n/cs.js").read_text(encoding="utf-8")
    for sid in ("t2_arm_villager", "t2_research"):
        assert f'"quest.{sid}.desc"' in en and f'"quest.{sid}.desc"' in cs
