"""GFA wiring: battlefield replay, squad cards, tactic stance, commander, tick pulse.

Static contracts locking the game-feel surfaces (P2-P6) to their truth sources.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

# NOTE: no `ui` marker — that lane is deselected by default (browser tests only);
# these are static source contracts and must run in the default dev lane.
pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_battlefield_replay_surfaces_present():
    src = _read("js/combat.js")
    for tid in ("replay-battlefield-arena", "replay-army-atk", "replay-army-def",
                "replay-phase-label", "replay-speed-toggle", "replay-play-toggle",
                "replay-scrub", "replay-clash-fx", "replay-volley"):
        assert tid in src, f"combat.js missing battlefield testid {tid}"
    # Groups render from the server snapshot truth, not invented numbers.
    assert "snapshot_after" in src
    assert "replay-hpbar" in src and "replay-moralebar" in src


def test_squad_preview_and_commander_surfaces_present():
    src = _read("js/combat.js")
    # squad unit cards are templated per unit key
    assert "squad-unit-${u.k}" in src, "combat.js missing squad unit card testid template"
    for tid in ("commander-card", "enemy-estimate", "outmatched-why", "tactic-stance"):
        assert tid in src, f"combat.js missing preview testid {tid}"
    # Commander card must have an explicit dormant (not-awakened) state.
    assert "commanderDormant" in src and 'data-state="dormant"' in src


def test_unit_stats_mirror_backend():
    """UNIT_STATS in combat.js must mirror squad_combat_v1.BASE_UNIT_STATS."""
    from game.mvp.squad_combat_v1 import BASE_UNIT_STATS
    src = _read("js/combat.js")
    m = re.search(r"const UNIT_STATS=\{(.*?)\};", src, re.S)
    assert m, "UNIT_STATS missing in combat.js"
    block = m.group(1)
    for unit, st in BASE_UNIT_STATS.items():
        um = re.search(unit + r":\{hp:(\d+),atk:(\d+),def:(\d+)\}", block)
        assert um, f"UNIT_STATS missing {unit}"
        assert (int(um.group(1)), int(um.group(2)), int(um.group(3))) == \
            (int(st["hp"]), int(st["atk"]), int(st["def"])), f"stat drift for {unit}"


def test_tick_pulse_liveness_wired():
    coach = _read("js/coach.js")
    app = _read("js/app.js")
    assert "observeTickPulse" in coach and "tick-pulse" in coach
    assert "observeTickPulse" in app, "refresh() must feed the tick pulse"
    # Ticker errors show human copy first; raw code only in the tooltip.
    assert "tickerErrorHuman" in coach


def test_gfa_i18n_keys_exist_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    keys = (
        "village.fieldSlotName",
        "combat.replayMorale", "combat.replayNoUnits",
        "combat.phase.approach", "combat.phase.clash", "combat.phase.morale",
        "combat.roleFrontline", "combat.roleRanged",
        "combat.commanderTitle", "combat.commanderDormant", "combat.commanderDungeonOnly",
        "combat.enemyUnknown", "combat.enemyEstimate", "combat.outmatchedWhy",
        "combat.stanceAggressive", "combat.stanceDefensive", "combat.stanceMobile",
        "shell.tickerErrorHuman", "shell.tickAlive", "shell.tickNext", "shell.tickPaused",
    )
    for key in keys:
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"


def test_replay_view_exposes_snapshot_after():
    """The view builder must pass battle truth (units + morale) to the battlefield."""
    from clients.game_api.service import build_replay_view_v1
    replay = {
        "version": 1, "battle_id": "b1", "tick": 10,
        "attacker": {"player_id": "a", "tactic": "AGGRESSIVE_PUSH"},
        "defender": {"player_id": "d", "tactic": "FORTIFY_DELAY"},
        "phases": [
            {"id": "approach", "events": [{"type": "damage", "side": "attacker", "amount": 3}],
             "snapshot_after": {"attacker_units": {"militia": 4}, "defender_units": {"militia": 5},
                                "attacker_morale": 96, "defender_morale": 88}},
        ],
        "outcome": {"winner": "attacker", "reason": "X", "loot": {}, "losses": {}},
    }
    view = build_replay_view_v1(replay=replay)
    fr = view["frames"][0]
    snap = fr.get("snapshot_after")
    assert snap, "frame must expose snapshot_after"
    assert snap["attacker_units"] == {"militia": 4}
    assert snap["defender_morale"] == 88
