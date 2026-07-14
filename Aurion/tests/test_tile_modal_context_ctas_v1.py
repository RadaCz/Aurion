"""Round-7 P1-6 (owner: "tile modal kontextový — vlastní tile→Vesnice,
žádný Průzkum na vlastní vesnici").

Harness verifies that clicking the player's OWN village tile shows a
primary "Open village" CTA (data-testid="map-modal-open-village") and NO
Scout button anywhere in the modal.

Also verifies "Riziko: unknown" placeholder does NOT appear (farm_list.js
skip when risk === 'unknown').
"""

from __future__ import annotations

import http.client

import pytest


def _preview_up() -> bool:
    try:
        conn = http.client.HTTPConnection("127.0.0.1", 8099, timeout=2)
        try:
            conn.request("GET", "/api/health")
            return conn.getresponse().status == 200
        finally:
            conn.close()
    except (OSError, http.client.HTTPException):
        return False


@pytest.mark.xdist_group(name="ui_harness")
@pytest.mark.skipif(not _preview_up(), reason="preview :8099 not running")
def test_own_tile_shows_open_village_cta_no_scout_v1() -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_6_tile_modal_own_village", headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid = boot.get("player_id")
        tok = boot.get("session_token")
        spawn = boot.get("spawn") or {}
        assert pid and tok

        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)

        ev.eval(
            "Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Map')?.click()"
        )
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,500))")
            if ev.eval("!!document.querySelector('.mapgrid .tile.me')"):
                break

        # Click the "me" (player's own village) tile
        clicked = ev.eval(
            "(function(){const t=document.querySelector('.mapgrid .tile.me');"
            " if(!t) return 'no_me_tile'; t.click(); return 'clicked';})()"
        )
        assert clicked == "clicked", f"P1-6: no own tile visible ({clicked})"
        ev.eval("new Promise(r=>setTimeout(r,700))")
        ev.screenshot("after")

        state = ev.eval(
            """
            (function(){
              const modal = document.querySelector('.map-bottom-sheet.open, [data-testid="map-tile-modal"]');
              if(!modal) return {no_modal:true};
              const openVillage = modal.querySelector('[data-testid="map-modal-open-village"]');
              const primary = modal.querySelector('[data-testid="map-modal-primary"]');
              const claimBtn = modal.querySelector('[data-testid="map-modal-claim"]');
              // Any button whose text contains scout — enable the Scout leak check.
              const scoutBtn = Array.from(modal.querySelectorAll('button')).find(b => /scout|průzkum|prozkoumej/i.test((b.textContent||'')));
              // Unknown-risk placeholder in farm-list chips
              const chips = Array.from(modal.querySelectorAll('.farm-list-chip')).map(c => (c.textContent||'').trim());
              const unknownRisk = chips.some(t => /unknown/i.test(t) && /risk|riziko/i.test(t));
              return {
                has_open_village: !!openVillage,
                open_village_text: openVillage ? (openVillage.textContent||'').trim() : null,
                has_other_primary: !!primary,
                has_claim: !!claimBtn,
                scout_btn_present: !!scoutBtn,
                scout_btn_text: scoutBtn ? (scoutBtn.textContent||'').trim().slice(0,80) : null,
                chips,
                unknown_risk_chip: unknownRisk,
              };
            })();
            """
        )
        assert not state.get("no_modal"), "P1-6: no modal opened for own tile"
        assert state["has_open_village"], (
            f"P1-6 FAIL: own tile modal missing [data-testid=map-modal-open-village]: {state!r}"
        )
        assert not state["scout_btn_present"], (
            f"P1-6 FAIL: own tile modal has a Scout button — owner explicitly: "
            f"'žádný Průzkum na vlastní vesnici'. Found: {state['scout_btn_text']!r}"
        )
        assert not state["unknown_risk_chip"], (
            f"P1-6 FAIL: 'Riziko: unknown' placeholder chip present on own tile: {state['chips']!r}"
        )
