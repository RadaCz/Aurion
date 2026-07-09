"""Travian spine A1 — target memory (tile modal + farm list).

Extends farmListEnrich (already read-time-projecting scout/raid history from
S.status.player_feed for farm list rows) to also surface known_defenders
(fog-gated — only when defense_estimate.confidence === "scouted", never
leaking troop composition on an unscouted tile) and the actual last_loot /
last_losses payloads (not just the verdict string), and wires the SAME
enrichment into the map tile modal (not just farm list rows) so a hovered
target shows the same real history everywhere.

A2 (camp cooldown/ready state) was implemented and then reverted in this same
slice: the backend field required editing clients/game_api/service.py, which
turned out to be pinned by an explicit docs/GOLD_0.md freeze-checkpoint hash
(test_freeze_manifest_verify.py) — discovered only via the dev-lane run, not
visible from a Step 0 code read. Deferred pending an explicit decision on how
to touch a GOLD_0 file; see the commit message / conversation for the report.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product, pytest.mark.contract]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _js(name: str) -> str:
    return (WEB / "js" / name).read_text(encoding="utf-8")


def test_known_defenders_only_surfaced_when_scouted():
    js = _js("farm_list.js")
    fn = js.split("function farmListEnrich", 1)[1].split("\nfunction farmListRowHtml", 1)[0]
    assert "known_units" in fn
    assert 'confidence' in fn and 'scouted' in fn, (
        "known defenders must be fog-gated on defense_estimate.confidence==='scouted'")


def test_last_loot_and_losses_extracted_not_just_verdict():
    js = _js("farm_list.js")
    fn = js.split("function farmListEnrich", 1)[1].split("\nfunction farmListRowHtml", 1)[0]
    assert "lastLoot" in fn
    assert "lastLosses" in fn


def test_tile_modal_shows_target_intel_for_actionable_targets():
    js = _js("world.js")
    assert "farmListEnrich" in js.split("function mapTileModalHtml", 1)[1].split("\nfunction ", 1)[0], (
        "tile modal must reuse the SAME enrichment as the farm list, not a duplicate scan")
    assert 'data-testid="tile-target-intel"' in js


def test_no_leftover_camp_state_references():
    """A2 was reverted (GOLD_0 freeze) — guard against half-shipped dead code.

    The pre-existing deckHit.kind==="npc_camp" string-literal check is fine;
    the reverted feature was always a `tile.npc_camp` DOT access (the field
    /api/game/map never actually sends now), which must not linger.
    """
    js = _js("world.js")
    assert "tile.npc_camp" not in js
    assert "map-tile-cooldown" not in js


def test_i18n_en_ssot_plus_cs():
    en = (WEB / "i18n" / "en.js").read_text(encoding="utf-8")
    cs = (WEB / "i18n" / "cs.js").read_text(encoding="utf-8")
    for key in ('"farmList.knownDefenders"', '"farmList.lastLoot"', '"farmList.lastLosses"'):
        assert key in en, f"{key} missing in en.js (SSOT)"
        assert key in cs, f"{key} missing in cs.js (mirror)"
