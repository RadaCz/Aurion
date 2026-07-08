"""Enforce the scout golden-path step (Brief D).

SCOUT_COMPLETED: a scout that arrived and brought intel (a SCOUT_REPORT event for
the player that is not all-dead / no_intel). Read-only state eval — no mutation,
no exactly-once concern.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

pytestmark = [pytest.mark.determinism]

from game.mvp.quests_v1 import _compute_progress, _eval_complete

ROOT = Path(__file__).resolve().parents[1]


def _eval_kwargs(wd, pid):
    return dict(owned=("v_001", {}), npc_tier1_wins=0, market_created=0,
                market_accepted=0, is_alliance_member=False, workdir=str(wd), player_id=pid)


def _write_events(wd, events):
    (wd / "events.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")


def test_scout_completed_true_when_report_with_intel():
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        _write_events(wd, [
            {"type": "SCOUT_REPORT", "payload": {"player_id": "p1", "survivors": 2, "no_intel": False}},
        ])
        cond = {"type": "SCOUT_COMPLETED", "gte": 1}
        assert _eval_complete(cond, **_eval_kwargs(wd, "p1")) is True
        prog = _compute_progress(cond, **_eval_kwargs(wd, "p1"))
        assert prog.get("have") == 1 and prog.get("need") == 1


def test_scout_completed_false_when_all_dead_no_intel():
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        _write_events(wd, [
            {"type": "SCOUT_REPORT", "payload": {"player_id": "p1", "survivors": 0, "no_intel": True}},
        ])
        assert _eval_complete({"type": "SCOUT_COMPLETED", "gte": 1}, **_eval_kwargs(wd, "p1")) is False


def test_scout_completed_ignores_other_players():
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        _write_events(wd, [
            {"type": "SCOUT_REPORT", "payload": {"player_id": "other", "no_intel": False}},
        ])
        assert _eval_complete({"type": "SCOUT_COMPLETED", "gte": 1}, **_eval_kwargs(wd, "p1")) is False


def test_golden_path_has_scout_target_step():
    d = json.loads((ROOT / "game/content/quests/tutorial_questline_vs1.json").read_text(encoding="utf-8"))
    quests = d["questlines"]["tutorial_vs1"]["quests"]
    scout_steps = [q for q in quests if (q.get("complete_when") or {}).get("type") == "SCOUT_COMPLETED"]
    assert scout_steps, "the spine must have a step gated on SCOUT_COMPLETED"
    en = (ROOT / "aurion_web/i18n/en.js").read_text(encoding="utf-8")
    cs = (ROOT / "aurion_web/i18n/cs.js").read_text(encoding="utf-8")
    for q in scout_steps:
        assert f'"quest.{q["id"]}.desc"' in en and f'"quest.{q["id"]}.desc"' in cs
