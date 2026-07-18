"""Golden path: extend the vs1 tutorial spine across the full loop (capstone).

Content-only extension of tutorial_questline_vs1 with completable steps that
chain the systems together: train a scout, build the Forge, be noticed + hold
the line (defense), and run an expedition. Every added step uses a complete_when
type the engine (quests_v1) already evaluates — no faked/uncompletable steps.
(craft->equip->role, scout-a-target and research-completed are reported gaps, not
added, because the engine/UI can't yet enforce them.)
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]

# complete_when types the JSON questline engine (quests_v1) evaluates.
SUPPORTED = {
    "VILLAGE_EXISTS", "BUILDING_LEVEL", "TROOP_COUNT", "NPC_WINS", "MARKET_CREATED",
    "MARKET_ACCEPTED", "THREAT_BELOW", "THREAT_AT_LEAST", "DD_EXPEDITION_COMPLETED",
    "DUNGEON_RUN_COMPLETED", "KEYS_SPENT", "KEYS_MINTED", "HERO_SALVAGE_COMPLETED",
    "HERO_SHARD_RECIPE_CRAFTED", "TILES_CLAIMED", "ALLIANCE_MEMBER", "LEADERBOARD_ACTION",
    "CLAIMED_QUESTS", "SEASON_VIEWED", "SEASON_END_STATE_VIEWED", "ALLIANCE_WAR_ACTION",
    "DAILY_CLAIMED", "SCOUT_COMPLETED", "RESEARCH_COMPLETED", "GEAR_EQUIPPED",
}

# NOTE (2026-07-18, owner-approved first-hour reorder): `t2_hold_the_line`
# (THREAT_BELOW) was REMOVED from the vs1 spine. With t2_threat_noticed at
# THREAT_AT_LEAST 35 and threat_gain_raid=35, threat lands exactly on 35, so a
# `THREAT_BELOW <= 40` step completed simultaneously with the step before it —
# and retaliation only fires at threat >= 60, so it had no content to teach. It
# is to come back later anchored on a REAL defensive signal (a repelled
# retaliation), not on a threat threshold. See DECISIONS.md.
NEW_STEPS = {
    "t2_train_scout": "TROOP_COUNT",
    "t2_build_workshop": "BUILDING_LEVEL",
    "t2_threat_noticed": "THREAT_AT_LEAST",
    "t2_dd_expedition": "DD_EXPEDITION_COMPLETED",
}


def _vs1_quests():
    d = json.loads((ROOT / "game/content/quests/tutorial_questline_vs1.json").read_text(encoding="utf-8"))
    return d["questlines"]["tutorial_vs1"]["quests"]


def test_new_steps_present_with_supported_conditions():
    quests = _vs1_quests()
    by_id = {q["id"]: q for q in quests}
    for sid, expect_type in NEW_STEPS.items():
        assert sid in by_id, f"golden-path step {sid} must be in the vs1 spine"
        cw = by_id[sid].get("complete_when") or {}
        assert cw.get("type") == expect_type, f"{sid} must complete via {expect_type}"


def test_every_step_condition_is_engine_supported():
    # the whole spine must remain completable — no un-evaluable step
    for q in _vs1_quests():
        ct = (q.get("complete_when") or {}).get("type")
        assert ct in SUPPORTED, f"{q['id']} uses unsupported complete_when {ct} (would be a dead step)"


def test_new_steps_registered_for_i18n():
    labels = (ROOT / "clients/game_api/ui_labels.py").read_text(encoding="utf-8")
    for sid in NEW_STEPS:
        assert sid in labels, f"{sid} must be registered in ui_labels (title/desc/cta keys)"


def test_new_steps_i18n_parity():
    en = (ROOT / "aurion_web/i18n/en.js").read_text(encoding="utf-8")
    cs = (ROOT / "aurion_web/i18n/cs.js").read_text(encoding="utf-8")
    for sid in NEW_STEPS:
        for suffix in ("", ".desc", ".cta"):
            key = f'"quest.{sid}{suffix}"'
            assert key in en, f"en.js missing {key}"
            assert key in cs, f"cs.js missing {key}"
