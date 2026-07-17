"""CONTRACT art. 3 — tile selection must survive a page refresh.

Contract sentence: "Pan/drag funguje, výběr je stabilní, přežije refresh."

Playtester CONTRACT AUDIT 2026-07-16 (iteration 2, CONTRACT-1 verdict
PARTIAL): physical click/pan/close all work, but after a page reload the
app lands on tab=village with S.sel=null and the FSM IDLE — the selection
is gone.

Fix under test: MapSelectionFSM persists the selected coords to
localStorage on select (cleared on close); paintMapFromData's afterRender
restores the selection (highlight + sheet) once the grid exists; the boot
restores the last scene tab, so a refresh mid-map returns to the map.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="heavy_io")
def test_art3_selection_survives_page_refresh_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_art3_sel_refresh", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', "
            f"JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1');"
            f"localStorage.setItem('aurion_onboard_step','done');"
            f"localStorage.setItem('aurion.locale','en');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=2500)

        ev.eval(
            "Array.from(document.querySelectorAll('#tabs .tab[data-tab=map]'))"
            ".forEach(b=>b.click())"
        )
        for _ in range(30):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('[data-testid^=map-tile-]')"):
                break
        ev.page.wait_for_timeout(1200)

        # Select a non-own tile with a REAL mouse click (CONTRACT-1 lesson:
        # synthetic el.click() bypasses the pointer pipeline).
        target = ev.eval(
            """
            (function(){
              const own=(S.sess&&S.sess.village_id)||"";
              const tiles=[...document.querySelectorAll('[data-testid^=map-tile-]')];
              const el=tiles.find(e=>{
                const r=e.getBoundingClientRect();
                if(r.width<10||r.top<80||r.bottom>window.innerHeight-120) return false;
                return true;
              });
              if(!el) return null;
              const m=(el.dataset.testid||'').match(/map-tile-(-?\\d+)-(-?\\d+)/);
              const r=el.getBoundingClientRect();
              return {x:Math.round(r.x+r.width/2), y:Math.round(r.y+r.height/2),
                      tx:m?Number(m[1]):null, ty:m?Number(m[2]):null};
            })()
            """
        )
        assert target and target.get("tx") is not None, "art3 pre: no clickable tile found"
        ev.page.mouse.click(target["x"], target["y"])
        ev.page.wait_for_timeout(900)

        before = ev.eval(
            "({state:(window.MapSelectionFSM||{}).state,"
            "  sel:S.sel?{x:S.sel.x,y:S.sel.y}:null,"
            "  sheet:!!document.querySelector('.map-bottom-sheet')})"
        )
        assert before.get("state") == "SHEET_OPEN" and before.get("sel"), (
            f"art3 pre: physical click did not select (got {before!r})"
        )
        sel_before = before["sel"]

        # --- refresh ---
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=2500)
        # The map must come back on its own (tab restore); give the grid
        # time to paint and the FSM to re-project.
        ev.page.wait_for_selector('[data-testid^=map-tile-]', timeout=45000)
        ev.page.wait_for_timeout(1500)

        after = ev.eval(
            "({tab:S.tab, state:(window.MapSelectionFSM||{}).state,"
            "  sel:S.sel?{x:S.sel.x,y:S.sel.y}:null,"
            "  highlighted:!!document.querySelector('.tile.sel'),"
            "  sheet:!!document.querySelector('.map-bottom-sheet')})"
        )
        assert after.get("tab") == "map", (
            f"CONTRACT art.3 FAIL: refresh dropped the player out of the map "
            f"(tab={after.get('tab')!r}) — the selection cannot survive a "
            f"refresh the player never sees."
        )
        assert after.get("sel") == sel_before, (
            f"CONTRACT art.3 FAIL: selection did not survive refresh "
            f"(before={sel_before!r}, after={after.get('sel')!r}) — "
            f"'výběr je stabilní, přežije refresh' violated."
        )
        assert after.get("state") == "SHEET_OPEN" and after.get("highlighted"), (
            f"CONTRACT art.3 FAIL: selection restored in state only "
            f"({after!r}) — no visible highlight/sheet after refresh."
        )

        # Closing after the restore must stick (no zombie re-open) and must
        # clear the persisted selection for the NEXT refresh.
        ev.eval("MapSelectionFSM.close()")
        ev.page.wait_for_timeout(400)
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=2500)
        ev.page.wait_for_selector('[data-testid^=map-tile-]', timeout=45000)
        ev.page.wait_for_timeout(1500)
        closed = ev.eval("({state:(window.MapSelectionFSM||{}).state})")
        assert closed.get("state") == "IDLE", (
            f"art3: a CLOSED selection resurrected after refresh "
            f"({closed!r}) — close intent must survive too."
        )
