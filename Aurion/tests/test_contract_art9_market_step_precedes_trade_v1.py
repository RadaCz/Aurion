"""CONTRACT art. 9 — the chain must build a Marketplace before it asks for trade.

P6 (PROGRESSION_INTEGRITY.md, 2026-07-20): creating OR accepting a trade requires
`village.buildings.market >= 1` (market.py:64-78, `_assert_player_has_marketplace`
— a progression gate, not the ops kill-switch). The live chain built only
farm/barracks/workshop, so both market quests were unreachable.

Measured before the fix: the rail offered `market_create_suggested`, the
autoplayer fired it 306 times, `market.json` was never created in the workdir,
and the quest stayed at have=0.

Measured that the building IS reachable (so this is a missing step, not a bug):
    VILLAGE_BUILD_START {village_id, building: "market"} -> buildings.market = 1
(The legacy BUILD command is disabled: "use VILLAGE_BUILD_START".)

Pin: a Marketplace step exists and comes BEFORE any quest that needs one.
"""

from __future__ import annotations

import json
import pathlib

REPO = pathlib.Path(__file__).resolve().parents[1]
QUESTLINE = REPO / "game" / "content" / "quests" / "tutorial_questline_vs1.json"

NEEDS_MARKETPLACE = ("t2_create_market_offer", "t2_accept_market_offer")


def _quests() -> list:
    doc = json.loads(QUESTLINE.read_text(encoding="utf-8"))
    return doc["questlines"]["tutorial_vs1"]["quests"]


def test_marketplace_step_exists_and_precedes_trade_v1() -> None:
    quests = _quests()
    ids = [str(q.get("id") or "") for q in quests]

    market_builds = [i for i, q in enumerate(quests)
                     if (q.get("complete_when") or {}).get("type") == "BUILDING_LEVEL"
                     and str((q.get("complete_when") or {}).get("building") or "") == "market"]
    assert market_builds, (
        "CONTRACT FAIL: no quest in the live chain builds a Marketplace, but "
        f"{list(NEEDS_MARKETPLACE)} cannot be completed without one "
        "(market.py:64-78). The chain asks for trade it can never reach."
    )

    first_build = min(market_builds)
    for qid in NEEDS_MARKETPLACE:
        if qid not in ids:
            continue
        assert first_build < ids.index(qid), (
            f"CONTRACT FAIL: {qid} (index {ids.index(qid)}) comes before the Marketplace "
            f"step (index {first_build}) — the chain asks to trade before it can."
        )


def test_marketplace_step_has_copy_v1() -> None:
    """A step with no copy shows the player a raw id."""
    quests = _quests()
    step = next((q for q in quests
                 if (q.get("complete_when") or {}).get("type") == "BUILDING_LEVEL"
                 and str((q.get("complete_when") or {}).get("building") or "") == "market"), None)
    assert step, "no Marketplace step to check copy for"
    qid = str(step["id"])

    labels = (REPO / "clients" / "game_api" / "ui_labels.py").read_text(encoding="utf-8")
    assert qid in labels, f"{qid} must be registered in ui_labels"
    for loc in ("en", "cs"):
        src = (REPO / "aurion_web" / "i18n" / f"{loc}.js").read_text(encoding="utf-8")
        for suffix in ("", ".desc", ".cta"):
            assert f'"quest.{qid}{suffix}"' in src, f"{loc}.js missing quest.{qid}{suffix}"
