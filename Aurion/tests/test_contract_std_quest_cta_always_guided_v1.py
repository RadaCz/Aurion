"""CONTRACT std. "no dead CTA / no silent fail" — the active objective is never invisible.

Deep-progression audit (2026-07-18): the live questline is tutorial_vs1. At
`t2_arm_villager` (GEAR_EQUIPPED >= 1) the player's inventory is empty and no
drivable gear action exists, so player_flow surfaced only `claim_reward` +
`build_farm` — the rail said "Arm a villager" while the action board pointed at
farms. `_quest_guidance` simply had no branch for that quest's CTA (`tab:army`),
so the objective produced no card at all. Same hole for `tab:village`,
`craft:shards` and `map:attack:*`.

A guidance card is intentionally DISABLED (api=None) — it does not fake an
action, it just keeps the current objective visible and honest while the
drivable actions stay available.

Pin: every CTA form used by the live questline yields a guidance card.
"""

from __future__ import annotations

import json
from pathlib import Path

from game.mvp.player_flow_v1 import _quest_guidance

REPO = Path(__file__).resolve().parents[1]


def _live_chain_ctas() -> set[str]:
    doc = json.loads((REPO / "game" / "content" / "quests" / "tutorial_questline_vs1.json")
                     .read_text(encoding="utf-8"))
    quests = doc["questlines"]["tutorial_vs1"]["quests"]
    out = set()
    for q in quests:
        cta = (q.get("cta") or {}).get("action") if isinstance(q, dict) else None
        if cta:
            out.add(str(cta))
    return out


def test_every_live_quest_cta_yields_guidance_v1() -> None:
    missing = []
    for cta in sorted(_live_chain_ctas()):
        # `system:*` CTAs are engine-driven (village founding) — the player has
        # nothing to navigate to, so they legitimately have no guidance card.
        if cta.startswith("system:"):
            continue
        if _quest_guidance(cta, "") is None:
            missing.append(cta)
    assert not missing, (
        f"CONTRACT std FAIL: these live-questline CTAs produce NO guidance card, so when the "
        f"objective has no drivable action the player sees an unrelated board (e.g. 'build farm') "
        f"while the rail asks for something else: {missing}"
    )


def test_guidance_cards_are_disabled_and_actionless_v1() -> None:
    """A guidance card must never pretend to be a clickable action."""
    for cta in ("tab:army", "tab:village", "craft:shards", "map:attack:npc:safe", "dungeon:raid:safe"):
        card = _quest_guidance(cta, "")
        assert card is not None, cta
        assert card.get("enabled") is False, f"{cta}: guidance must be disabled, got {card}"
        assert card.get("api") is None, f"{cta}: guidance must carry no api, got {card}"
        assert str(card.get("label") or "").strip(), f"{cta}: guidance needs a label"
