"""A5 (solo-core brief 2026-07-28, playtest gate) — gear/craft flow is FIRST-CLASS.

Owner's finding: the core payoff loop (clear dungeon → gear drops → equip commander /
arm squad → stronger → next dungeon) was buried in a collapsed <details> drawer under
the training grid. A fresh player never saw it. Comply-forward of the previous "gear as
2nd layer" decision: paperdoll + stash + shards render RIGHT UNDER the commander card;
the squad workshop sits BEFORE the rally/expedition panel; the drawer stays for gear-
roles only.

Locked here (as a live click-shaped proof, not just source order): on a fresh guest
whose army is unlocked (barracks queued/present), Army tab renders the gear paper-doll
and the squad workshop WITHOUT the user having to expand any drawer.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="heavy_io")
def test_army_shows_paperdoll_and_workshop_at_rest_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="a5_gear_promoted", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]

        # Unlock the army panel: queue barracks and tick until it lands.
        ev.api_post_json(
            "/api/game/quick/build?building=barracks",
            {"player_id": pid, "session_token": tok, "client_request_id": "a5_bar"},
        )
        for _ in range(20):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            st = ev.api_get_json(f"/api/game/status?player_id={pid}")
            if int(((st.get("village") or {}).get("buildings") or {}).get("barracks") or 0) >= 1:
                break

        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3500)

        ev.eval("Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Army')?.click()")
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('[data-testid=\"army-hero-gear-panel-inline\"]')"):
                break

        # 1. Paper-doll (commander gear) renders WITHOUT opening any drawer.
        assert ev.eval("!!document.querySelector('[data-testid=\"army-hero-gear-panel-inline\"]')"), (
            "A5 FAIL: hero gear panel is not first-class in Army — it must render without opening a drawer"
        )
        assert ev.eval("!!document.querySelector('[data-testid=\"gear-paperdoll\"]')"), (
            "A5 FAIL: paper-doll is missing from the first-class gear panel"
        )
        # 2. Squad workshop renders WITHOUT opening any drawer.
        assert ev.eval("!!document.querySelector('[data-testid=\"squad-workshop-inline\"]')"), (
            "A5 FAIL: squad workshop is not first-class in Army"
        )
        assert ev.eval("!!document.querySelector('[data-testid=\"squad-workshop\"]')"), (
            "A5 FAIL: inner squad-workshop testid missing (wrapping must not overwrite it)"
        )
        # 3. The drawer stays collapsed (its remaining content is gear-roles reference).
        drawer_open = ev.eval(
            "(function(){var d=document.querySelector('[data-testid=\"army-gear-drawer\"]'); return d?d.open:null;})()"
        )
        assert drawer_open is False, (
            f"A5 FAIL: the drawer must stay collapsed at rest (gear/workshop are first-class now); open={drawer_open!r}"
        )
        # 4. Order: hero-gear panel appears BEFORE the training roster.
        order = ev.eval(
            "(function(){var a=document.querySelector('[data-testid=\"army-hero-gear-panel-inline\"]');"
            "var b=document.querySelector('[data-testid=\"army-roster\"]');"
            "if(!a||!b) return null;"
            "return (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) ? 'gear_before_roster' : 'roster_before_gear';})()"
        )
        assert order == "gear_before_roster", f"A5 FAIL: gear must sit above training, got order={order!r}"
        ev.screenshot("a5_gear_promoted_army")
