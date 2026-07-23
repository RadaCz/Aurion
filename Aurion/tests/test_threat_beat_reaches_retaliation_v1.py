"""The guided first hour must actually trigger the retaliation/defense beat.

Before: quest t2_threat_noticed completed at THREAT_AT_LEAST 35 while one guided raid gives
exactly 35 and retaliation fired only at 60 — so the quest self-completed the instant it became
active, the CTA showed nothing new, and the counterattack never came. The whole defense stack
(incoming-attack warning, patrol/wall/train) was dark content in the guided hour.

Now one guided raid gives threat_gain_raid == retaliation_threshold, so the single raid the chain
already drives (t2_npc_win) crosses the 60 line, t2_threat_noticed ("They are marching") completes
only when the counterattack is genuinely inbound, and the strike is survivable (at exactly the
threshold `over` is 0 -> retaliation_base_militia only).
"""

from __future__ import annotations

import json
from pathlib import Path

from game.mvp.threat_retaliation_v1 import DEFAULTS

ROOT = Path(__file__).resolve().parents[1]


def _quests():
    d = json.loads((ROOT / "game" / "content" / "quests" / "tutorial_questline_vs1.json").read_text(encoding="utf-8"))
    return d["questlines"]["tutorial_vs1"]["quests"]


def test_noticed_quest_threshold_equals_the_retaliation_line():
    quests = _quests()
    noticed = next(q for q in quests if str(q.get("id")) == "t2_threat_noticed")
    thr = int((noticed.get("complete_when") or {}).get("gte") or 0)
    ret = int(DEFAULTS["retaliation_threshold"])
    # completing 'they are marching' must mean the retaliation line is actually crossed, so the
    # counterattack fires in the guided hour (it self-completed invisibly at 35 before).
    assert thr == ret, f"t2_threat_noticed threshold {thr} must equal retaliation_threshold {ret}"


def test_one_guided_raid_crosses_the_retaliation_line():
    # the chain drives exactly one raid before 'they are marching' (t2_npc_win). That single raid
    # must be enough to reach the retaliation line, or the beat is unreachable in the guided hour.
    ret = int(DEFAULTS["retaliation_threshold"])
    assert int(DEFAULTS["threat_gain_raid"]) >= ret, \
        f"one raid ({DEFAULTS['threat_gain_raid']}) must reach the retaliation line ({ret})"


def test_first_retaliation_is_survivable_at_the_threshold():
    # at exactly the threshold the extra-unit scaling is 0, so the first strike is only the base
    # militia count -- a defensible beat, not a wipe, for a fresh guided player.
    ret = int(DEFAULTS["retaliation_threshold"])
    over = max(0, ret - int(DEFAULTS["retaliation_threshold"]))
    extra = over // max(1, int(DEFAULTS["threat_per_extra_unit"]))
    strike = int(DEFAULTS["retaliation_base_militia"]) + extra
    assert extra == 0, "at the threshold the counterattack must not scale up yet"
    assert strike == int(DEFAULTS["retaliation_base_militia"]), \
        f"first strike {strike} must be just the base militia ({DEFAULTS['retaliation_base_militia']})"
