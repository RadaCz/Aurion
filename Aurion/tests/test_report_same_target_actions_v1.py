"""Report cards close the loop on the SAME target (UI audit #15/#39, P1/P0).

A battle or scout report with real coordinates offers "Raid again",
"Scout again" and "Open target on map" (center + select), all bound to the
report's own coords. And the CTA never lies: when the backend sent no
next_action and the card has no coordinates, we render NO button — a generic
"Open map" pretending to be a target action loses the player's context.
Static contracts.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_no_fake_open_map_fallback():
    src = _read("js/reports.js")
    fn = src.split("function reportCtaHtml")[1]
    fn = fn[:fn.index("\nfunction ")]
    assert 'if(!act) return ""' in fn.replace(" ", "").replace('if(!act)return""', 'if(!act) return ""'), \
        "missing next_action must render nothing, not a fake Open map"
    assert "switchTab('map')" not in fn, "reportCtaHtml must not invent a map CTA"


def test_same_target_row_bound_to_report_coords():
    src = _read("js/reports.js")
    assert "reportTargetActionsHtml" in src
    for tid in ("report-raid-again", "report-scout-again", "report-open-target"):
        assert tid in src, f"same-target row missing {tid}"
    # buttons carry the report's own coords, wired via dataset (no inline onclick)
    assert "data-rt-x" in src and "data-rt-y" in src
    fn = src.split("function reportTargetActionsHtml")[1]
    fn = fn[:fn.index("\nfunction ")]
    assert "coordinates" in fn, "row must be gated on real coordinates"


def test_open_target_centers_map_and_selects_tile():
    src = _read("js/reports.js")
    wiring = src.split("data-rt-action")[-1]
    assert "centerMapOnTile" in src, "Open target must center the map, not just switch tabs"
    assert "selectTile" in src and "tileAtCoords" in src, \
        "Open target must SELECT the target tile so its context panel opens"
    assert "openAttackModal" in src, "Raid again must open the prepared attack modal"
    assert "doScout" in src, "Scout again must reuse the real scout action"
    _ = wiring


def test_feed_battle_item_carries_target_coords():
    # The runtime audit's defeat card said only "at npc_village_0" — no coords
    # anywhere in the item, so no honest target action was possible. The feed
    # projection resolves the target village to map coords (villages map is
    # already an input; read-time only, golden-safe).
    from game.mvp.player_feed_v1 import build_player_feed
    villages = {"npc_village_0": {"x": 5, "y": 0, "owner_id": "npc_1"}}
    reports = [{"kind": "battle", "winner": "DEFENDER", "resolve_tick": 7, "id": "b1",
                "to": "npc_village_0", "attacker_id": "p1",
                "attacker_losses": {"militia": 3}}]
    feed = build_player_feed(events=[], reports_recent=reports, player_id="p1",
                             owned_village_ids=["v1"], villages=villages)
    battle = [i for i in feed if i.get("kind") == "RAID_RESULT"]
    assert battle, f"battle item missing from feed: {feed}"
    assert battle[0].get("target") == {"village_id": "npc_village_0", "x": 5, "y": 0}


def test_view_model_prefers_explicit_target_coords():
    src = _read("js/reports.js")
    assert "it.target" in src, "reportViewModel must read the explicit target field"


def test_same_target_i18n_keys_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("report.action.raid_again", "report.action.scout_again", "report.action.open_target"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
