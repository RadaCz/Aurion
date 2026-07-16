"""Round-15 BLOK D — village visual contract.

Owner playtest 16.7.: "celá vesnice vypadá rozbitě" — diagnosis:
18 ghost slots (empty interior + field parcels) drown the 3 real
buildings. Each empty slot rendered its own building sprite ghost +
a permanent name plate ("Barracks" hovering in the grass).

Visual contract locked here (rules from owner goal):
  1. Built = solid + label + level; empty slot = small decent marker,
     NO ghost sprite.
  2. (deferred to design pass) Only ONE recommended next-slot highlighted.
  3. (deferred) Tooltips: max 1, dismisses on hover-out + re-render.
  4. NO floating labels without object ("Barracks" in grass = bug).
  5. Composition fits 1920×1080 + 1280×800.

This test locks in rules 1 (partial) + 4:
  * Empty interior slots have NO `.building-name-plate`
  * Empty interior slots have NO `.interior-art-ghost` sprite
  * Empty interior slots DO have `.building-empty-marker` (visible
    affordance — "you can build here")
  * Built interior slots keep their `.building-name-plate` + sprite
"""

from __future__ import annotations

import pytest


def _boot_play(ev, base_url, pid, tok):
    ev.set_viewport("desktop_hd")
    ev.goto("/play.html")
    ev.eval(
        f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
        f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
    )
    ev.goto("/play.html")
    ev.wait_load(extra_wait_ms=3000)
    # Ensure village tab is active + rendered
    ev.eval("if(typeof switchTab==='function') switchTab('village');")
    ev.eval("new Promise(r=>setTimeout(r,1200))")


@pytest.mark.xdist_group(name="heavy_io")
def test_r15d_fresh_village_no_floating_labels_or_ghosts_v1(ui_harness_base_url) -> None:
    """Fresh guest (barracks/workshop/market all lv=0): every interior
    empty slot must have the empty marker and NOT the name plate or ghost."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r15d_fresh_village_no_ghost", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        _boot_play(ev, ui_harness_base_url, pid, tok)

        # Scan all interior (non-field) slots. For each, check state and
        # verify the visual contract.
        report = ev.eval(
            """
            (function(){
              const slots = document.querySelectorAll('.village-slot.isoCenter:not(.isoField)');
              const out = [];
              slots.forEach(s => {
                const state = s.getAttribute('data-state') || '';
                const bid = s.getAttribute('data-bid') || '';
                const hasPlate = !!s.querySelector('.building-name-plate');
                const hasMarker = !!s.querySelector('.building-empty-marker');
                const hasGhost = !!s.querySelector('.interior-art-ghost');
                const emptyArt = !!s.querySelector('.interior-art-empty');
                out.push({bid, state, hasPlate, hasMarker, hasGhost, emptyArt});
              });
              return out;
            })();
            """
        )
        assert report, "R15-D FAIL: no interior slots found in village render"

        for slot in report:
            bid = slot.get("bid", "?")
            state = slot.get("state", "?")
            if state in ("buildable", "locked"):
                # Empty slot: NO name plate, NO ghost sprite, YES marker
                assert not slot.get("hasPlate"), (
                    f"R15-D FAIL rule 4: empty slot '{bid}' still has building-name-plate. "
                    f"Owner symptom: 'Barracks' floats in the grass. slot={slot!r}"
                )
                assert not slot.get("hasGhost"), (
                    f"R15-D FAIL rule 1: empty slot '{bid}' still has interior-art-ghost sprite. "
                    f"Owner symptom: 18 ghosts drown 3 real buildings. slot={slot!r}"
                )
                assert slot.get("hasMarker"), (
                    f"R15-D FAIL rule 1: empty slot '{bid}' missing building-empty-marker "
                    f"('+' affordance). slot={slot!r}"
                )
            elif state == "built" or state == "building":
                # Built slot: YES name plate, NO marker
                assert slot.get("hasPlate"), (
                    f"R15-D FAIL: built slot '{bid}' missing building-name-plate. slot={slot!r}"
                )
                assert not slot.get("hasMarker"), (
                    f"R15-D FAIL: built slot '{bid}' has empty-marker (should only be for buildable). slot={slot!r}"
                )
        ev.screenshot("fresh_village_no_ghost")


@pytest.mark.xdist_group(name="heavy_io")
def test_r15d_aged_village_built_slots_have_plate_v1(aged_world) -> None:
    """Aged world: built barracks/workshop/market slots have the full
    name plate and sprite. Contract for rule 1 built-side."""
    from tools.ui_evidence_v1 import UIEvidence

    base_url, ctx = aged_world
    pid, tok = ctx["player_id"], ctx["session_token"]

    with UIEvidence(slice="p1_r15d_aged_village_built", base_url=base_url, headless=True) as ev:
        _boot_play(ev, base_url, pid, tok)

        # Force fresh render after aged fixture built things
        ev.eval("if(typeof window.refresh==='function') window.refresh(true);")
        ev.eval("new Promise(r=>setTimeout(r,1500))")

        built_report = ev.eval(
            """
            (function(){
              const ids = ['barracks','workshop','market'];
              return ids.map(id => {
                const s = document.querySelector('.village-slot[data-bid="'+id+'"]');
                if(!s) return {bid:id, missing:true};
                return {
                  bid: id,
                  state: s.getAttribute('data-state') || '',
                  hasPlate: !!s.querySelector('.building-name-plate'),
                  hasMarker: !!s.querySelector('.building-empty-marker'),
                  hasLvBadge: !!s.querySelector('.lvtag,.field-lv-badge'),
                };
              });
            })();
            """
        )
        for slot in built_report:
            bid = slot.get("bid")
            assert not slot.get("missing"), f"R15-D aged FAIL: village-slot for '{bid}' missing from DOM"
            state = slot.get("state")
            assert state == "built", (
                f"R15-D aged FAIL: '{bid}' state='{state}' (expected 'built'). "
                f"Fixture built it but village render doesn't reflect. slot={slot!r}"
            )
            assert slot.get("hasPlate"), (
                f"R15-D aged FAIL: built '{bid}' missing name plate. slot={slot!r}"
            )
            assert slot.get("hasLvBadge"), (
                f"R15-D aged FAIL: built '{bid}' missing level badge. slot={slot!r}"
            )
            assert not slot.get("hasMarker"), (
                f"R15-D aged FAIL: built '{bid}' still shows empty-marker. slot={slot!r}"
            )
        ev.screenshot("aged_village_built_plates")
