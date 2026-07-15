"""Round-12 R12-C1 optimistic ack proof (owner: "hra se seká" — click
must instantly confirm, no waiting for the ~6s poll).

Click harness measures the wall-clock between click-fire and the
button carrying `data-pending="true"`. Owner target: ack <200 ms.

Applied wrapper (js/pending_ack.js `wrapPendingAck`) is on the attack-
modal-confirm handler (combat.js) — highest-touch action button.
Additional handlers (expedition send, research start, quick/build,
quick/train) are TODOs for follow-up slices; the pattern is proven
here with one button.
"""

from __future__ import annotations

import time
import uuid

import pytest


@pytest.mark.xdist_group(name="ui_harness")
def test_raid_confirm_shows_pending_state_within_200ms_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r12_pending_ack", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]

        # Setup: barracks + militia (so raid CTA is enabled). This is
        # harness pre-state, not a proof — the CLICK measurement below
        # is the proof.
        ev.api_post_json(
            "/api/game/quick/build?building=barracks",
            {"player_id": pid, "session_token": tok,
             "client_request_id": f"r12c1_bld_{uuid.uuid4().hex}"},
        )
        for _ in range(15):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            st = ev.api_get_json(f"/api/game/status?player_id={pid}")
            if int(((st.get("village") or {}).get("buildings") or {}).get("barracks") or 0) >= 1:
                break
        ev.api_post_json(
            "/api/game/quick/train?unit=militia&n=4",
            {"player_id": pid, "session_token": tok,
             "client_request_id": f"r12c1_train_{uuid.uuid4().hex}"},
        )
        for _ in range(30):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            st = ev.api_get_json(f"/api/game/status?player_id={pid}")
            if int(((st.get("troops") or {}).get("militia") or 0)) >= 3:
                break

        # Load play.html + refresh so S.status.troops sees the militia
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)
        ev.eval("(async()=>{if(typeof refresh==='function') await refresh(true);})();")
        ev.eval("new Promise(r=>setTimeout(r,1200))")

        # wrapPendingAck must be exposed globally
        has_wrapper = ev.eval("typeof window.wrapPendingAck === 'function'")
        assert has_wrapper, "R12-C1 STEP 0: wrapPendingAck helper not loaded"

        # Open the attack modal via the same click chain a player uses.
        ev.eval("Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Map')?.click()")
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('.mapgrid .tile:not(.map-cell-void)')"):
                break

        # Pick an NPC/foreign tile from target_deck (server-side)
        status = ev.api_get_json(f"/api/game/status?player_id={pid}")
        deck = status.get("target_deck") or []
        cand = next(
            (e for e in deck if isinstance(e, dict)
             and str(e.get("action_kind") or "").lower() in ("raid", "scout")
             and (e.get("tile") or {}).get("x") is not None),
            None,
        )
        if not cand:
            pytest.skip("R12-C1: no attack-able target in deck for fresh guest")
        x, y = int(cand["tile"]["x"]), int(cand["tile"]["y"])

        # Open tile modal (centerMap + click tile fallback via selectTile)
        ev.eval(f"if(typeof centerMapOnTile==='function') centerMapOnTile({x},{y});")
        ev.eval("new Promise(r=>setTimeout(r,900))")
        ev.eval(
            f"(function(){{"
            f"const el=document.querySelector('[data-testid=\"map-tile-{x}-{y}\"]');"
            f"if(el){{el.click();return;}}"
            f"const t=(typeof tileAtCoords==='function')?tileAtCoords({x},{y}):null;"
            f"if(t&&typeof selectTile==='function') selectTile(t,null,null);"
            f"}})()"
        )
        ev.eval("new Promise(r=>setTimeout(r,900))")

        # Click raid CTA on tile modal — or open the "more" fold and click
        # blind-attack CTA if the tile is unscouted
        ev.eval(
            "(function(){"
            "let b=document.querySelector('[data-testid=\"map-modal-primary\"]');"
            "if(b && !b.disabled && !/scout/i.test(b.textContent||'')){b.click();return;}"
            "const det=document.querySelector('.game-modal-more');"
            "if(det) det.open=true;"
            "b=document.querySelector('[data-testid=\"map-modal-blind-attack\"]');"
            "if(b) b.click();"
            "})()"
        )
        # Wait for attack-modal to render
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,200))")
            if ev.eval("!!document.querySelector('[data-testid=\"attack-modal-confirm\"]')"):
                break
        assert ev.eval("!!document.querySelector('[data-testid=\"attack-modal-confirm\"]')"), (
            "R12-C1 pre: could not open attack modal via clicks"
        )

        # THE MEASUREMENT: click confirm and time until data-pending shows.
        # Use a client-side start timestamp + poll for data-pending every
        # 20ms up to 500ms cap. Report wall-clock delta.
        t0 = time.perf_counter()
        latency_ms = ev.eval(
            """
            (async function(){
              const btn = document.querySelector('[data-testid="attack-modal-confirm"]');
              const t0 = performance.now();
              btn.click();
              for (let i=0; i<50; i++){  // up to ~500ms
                if(btn.hasAttribute('data-pending')) return performance.now() - t0;
                await new Promise(r => setTimeout(r, 10));
              }
              return -1;
            })();
            """
        )
        wall_ms = (time.perf_counter() - t0) * 1000
        ev.screenshot("after_confirm_click_pending")

        assert latency_ms >= 0, (
            f"R12-C1 FAIL: attack-modal-confirm never showed data-pending within 500ms. "
            f"wall={wall_ms:.1f}ms — the wrapPendingAck wrapper isn't firing on this button."
        )
        assert latency_ms < 200, (
            f"R12-C1 FAIL: pending state took {latency_ms:.1f}ms > 200ms target. "
            f"wall={wall_ms:.1f}ms — perceived-latency owner target missed."
        )
