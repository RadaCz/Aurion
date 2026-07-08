"""Battle replay = a watchable fight, not a summary.

The replay view already carries per-phase truth (build_replay_view_v1):
frames[].snapshot_after {attacker_units, defender_units, *_morale} and
frames[].events[] damage {amount, side, *_hp_after, *_morale_after}. The
renderer must PLAY that over time — both sides as figurines that fall as counts
drop, a real aggregate HP pool bar that drains from *_hp_after, floating damage
numbers, morale, phases, and step/play controls — driven by real data only.

Static source contract (aurion_web/) + one data-truth guard on the projection.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _fn_body(src: str, header: str) -> str:
    i = src.index(header)
    start = src.index("{", i)
    depth = 0
    for j in range(start, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[start : j + 1]
    raise AssertionError(f"unbalanced braces after {header!r}")


# --- the fight is played from real data -------------------------------------

def test_hp_pool_bar_drains_from_real_hp_after():
    src = _read("js/combat.js")
    assert "function replayFrameHp" in src, "need a per-frame HP-pool reader"
    body = _fn_body(src, "function replayFrameHp")
    # HP comes from the resolver's own hp_after fields, not fabricated
    assert "defender_hp_after" in body and "attacker_hp_after" in body
    # a baseline so the bar can show a percentage that drops
    assert "function replayHpBaseline" in src
    # applyReplayFrame drives the HP bars per frame index (drops between frames)
    apply = _fn_body(src, "function applyReplayFrame")
    assert "replayFrameHp(" in apply, "applyReplayFrame must read HP for the current frame"
    assert "replay-hp-atk" in apply and "replay-hp-def" in apply


def test_figurine_attrition_from_survivors_plus_losses():
    src = _read("js/combat.js")
    assert "function replayInitialUnits" in src, "initial roster reader required"
    body = _fn_body(src, "function replayInitialUnits")
    # initial roster = survivors (snapshot) + losses (identity), no invention
    assert "losses" in body
    # individual figurines, with a fallen state that grows as units die
    assert "replay-fig-fallen" in src, "fallen figurines mark the dead"
    assert "unitFigurineHtml" in src, "reuse the shared figurine, not an ad-hoc sprite"
    assert "function replayFigurineRowHtml" in src


def test_floating_damage_numbers_from_event_amount():
    src = _read("js/combat.js")
    assert "replay-dmg-float" in src, "hits show floating damage numbers"
    apply = _fn_body(src, "function applyReplayFrame")
    # the float is minted from the frame's damage events (amount), on the struck side
    assert "amount" in apply and "replay-army-def" in apply and "replay-army-atk" in apply


def test_step_controls_present():
    src = _read("js/combat.js")
    for tid in ("replay-step-fwd", "replay-step-back"):
        assert tid in src, f"missing step control {tid}"
    # play + speed still there (existing controls preserved)
    for tid in ("replay-play-toggle", "replay-speed-toggle", "replay-scrub"):
        assert tid in src, f"regressed existing control {tid}"


def test_existing_battlefield_surfaces_preserved():
    src = _read("js/combat.js")
    for tid in ("replay-board", "replay-battlefield-arena", "replay-army-atk",
                "replay-army-def", "replay-phase-label", "replay-clash-fx",
                "replay-volley", "replay-hpbar", "replay-moralebar", "replay-unit-militia"):
        assert tid in src, f"combat.js regressed battlefield surface {tid}"


def test_new_i18n_keys_parity():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("combat.replayHp", "combat.replayStepFwd", "combat.replayStepBack", "combat.replayFallen"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"


# --- the data actually carries what the renderer plays -----------------------

def test_projection_surfaces_per_phase_state_and_hp():
    from clients.game_api.service import build_replay_view_v1

    replay = {
        "battle_id": "b_test",
        "tick": 16,
        "attacker": {"tactic": "AGGRESSIVE_PUSH"},
        "defender": {"tactic": "FORTIFY_DELAY"},
        "outcome": {"winner": "attacker", "losses": {"defender": {"militia": 2}}, "loot": {}},
        "phases": [
            {"id": "approach", "events": [
                {"type": "damage", "side": "attacker", "amount": 7, "defender_hp_after": 33},
            ], "snapshot_after": {"attacker_units": {"militia": 4}, "defender_units": {"militia": 3},
                                   "attacker_morale": 98, "defender_morale": 92}},
            {"id": "clash", "events": [
                {"type": "damage", "side": "attacker", "amount": 8, "defender_hp_after": 25},
            ], "snapshot_after": {"attacker_units": {"militia": 4}, "defender_units": {"militia": 1},
                                   "attacker_morale": 96, "defender_morale": 82}},
        ],
    }
    view = build_replay_view_v1(replay=replay)
    frames = view["frames"]
    assert len(frames) == 2
    # per-phase unit counts drop (3 -> 1) — the attrition the figurines render
    assert frames[0]["snapshot_after"]["defender_units"]["militia"] == 3
    assert frames[1]["snapshot_after"]["defender_units"]["militia"] == 1
    # events carry the hp_after the HP bar drains from
    assert frames[0]["events"][0]["defender_hp_after"] == 33
    assert frames[1]["events"][0]["defender_hp_after"] == 25
