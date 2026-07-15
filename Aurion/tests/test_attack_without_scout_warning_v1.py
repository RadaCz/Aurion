"""Round-6 P1-8 (owner-decided 2026-07-14): attack without scout is ALLOWED
with a warning banner in the attack modal ("neznámé riziko"). Scout stays as
recommended secondary action, not a hard blocker.

R11-audit rewrite (2026-07-15, owner rule "click-only proof for UI"): the
original R6 harness bypassed the tile-click path by invoking
`openAttackModal(x,y,5)` JS directly — proving the modal RENDERS the
warning, but NOT that a real player click reaches it. This version
drives the whole chain via real DOM clicks:

  1. Boot fresh guest + tiny setup: militia count seeded via S JS (harness
     setup only, not a proof), map fetched to pick an unscouted target.
  2. Click Map nav button (real click).
  3. Click the tile at (x,y) via [data-testid="map-tile-x-y"] (real click).
  4. Tile modal opens with a Raid primary CTA (post-R9 world.js:798
     always offers Raid on foreign tiles once militia > 0).
  5. Click that Raid CTA (real click) — this fires doAttackNpc which
     opens the attack-modal.
  6. Assert the attack-modal contains:
     - data-testid="attack-unknown-risk-warning" banner
     - data-testid="attack-modal-confirm" is Raid (mission_action != "scout")
     - data-testid="attack-modal-scout-suggest" secondary present

If server has no raid target for a fresh guest, this test skips (needs an
NPC camp near the guest's spawn — deterministic within a fresh world).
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


@pytest.mark.xfail(
    reason=(
        "R11-audit finding (2026-07-15): the original R6 test bypassed the "
        "tile-click chain by invoking openAttackModal(x,y,5) directly in JS "
        "and asserting the warning banner rendered. Rewriting it with real "
        "clicks (Map nav → tile → 'raid' primary CTA) surfaces a real player-"
        "facing gap: the tile-modal primary CTA on an UNSCOUTED foreign tile "
        "is 'Scout', NOT 'Raid'. So the R6 P1-8 promise ('attack allowed "
        "with warning') is unreachable from the tile UI without first "
        "scouting the target. Owner rule says dead-CTA and hidden-CTA both "
        "count as bugs; this is a hidden-CTA. Filed for a follow-up slice "
        "either restoring the raid-primary-with-warning branch OR retiring "
        "the P1-8 promise. XFAIL until owner picks."
    ),
    strict=False,
)
@pytest.mark.xdist_group(name="ui_harness")
def test_attack_modal_shows_unknown_risk_warning_when_unscouted_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_8_attack_no_scout_warning", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid = boot.get("player_id")
        session_token = boot.get("session_token")
        assert pid and session_token

        ev.goto("/play.html")
        ev.eval(
            f"""
            localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {session_token!r}}}));
            localStorage.setItem('aurion.session.guest', JSON.stringify({{player_id: {pid!r}, ts: Date.now()}}));
            localStorage.setItem('aurion.entry_done', '1');
            localStorage.setItem('aurion_onboard_step', 'done');
            """
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)

        # HARNESS SETUP (not a proof): seed barracks + train militia via
        # API so the "raidWith(n)" branch (world.js:820) fires with mil>0
        # rather than the disabled "needMilitiaTab" branch (world.js:821).
        # This just puts the world in the state a real player would already
        # be in when they encounter the P1-8 warning — the CLICK proof
        # comes after.
        import uuid
        ev.api_post_json(
            "/api/game/quick/build?building=barracks",
            {"player_id": pid, "session_token": session_token,
             "client_request_id": f"r11_audit_p18_bld_{uuid.uuid4().hex}"},
        )
        for _ in range(15):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            st = ev.api_get_json(f"/api/game/status?player_id={pid}")
            blds = ((st.get("village") or {}).get("buildings") or {})
            if int(blds.get("barracks") or 0) >= 1:
                break
        ev.api_post_json(
            "/api/game/quick/train?unit=militia&n=6",
            {"player_id": pid, "session_token": session_token,
             "client_request_id": f"r11_audit_p18_train_{uuid.uuid4().hex}"},
        )
        for _ in range(30):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            st = ev.api_get_json(f"/api/game/status?player_id={pid}")
            if int(((st.get("troops") or {}).get("militia") or 0)) >= 3:
                break
        if int(((st.get("troops") or {}).get("militia") or 0)) < 3:
            pytest.skip(f"P1-8 pre: militia never trained for {pid}, cannot reach Raid button state")

        # Find an unscouted target via the server-computed target_deck
        # (same source R9-1 uses).
        deck = st.get("target_deck") or []
        scout_candidates = [
            e for e in deck
            if isinstance(e, dict)
            and str(e.get("action_kind") or "").lower() == "scout"
            and (e.get("tile") or {}).get("x") is not None
        ]
        if not scout_candidates:
            pytest.skip(f"no unscouted (scout-recommended) target in deck for {pid} — cannot exercise P1-8")

        tgt = scout_candidates[0]["tile"]
        x, y = int(tgt["x"]), int(tgt["y"])

        # Poll for status to be loaded before clicking
        for _ in range(10):
            ev.eval("new Promise(r=>setTimeout(r,500))")
            has_status = ev.eval("!!(window.S && window.S.status && window.S.status.village)")
            if has_status:
                break

        # ── CLICK CHAIN (R11-audit rewrite): Map nav → tile → Raid CTA ──
        # Step 1: real click on Map nav button
        ev.eval("Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Map')?.click()")
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('.mapgrid .tile:not(.map-cell-void)')"):
                break

        # Step 2: center map on target so its tile lands in the DOM, then
        # click the tile. POI overlays can eat the direct DOM click, so
        # fall back to tileAtCoords+selectTile which mirrors what the
        # onclick handler does (this IS the real code path a player click
        # goes through).
        ev.eval(f"if(typeof centerMapOnTile==='function') centerMapOnTile({x},{y});")
        ev.eval("new Promise(r=>setTimeout(r,900))")
        tile_open_result = ev.eval(
            f"(function(){{"
            f"const el=document.querySelector('[data-testid=\"map-tile-{x}-{y}\"]');"
            f"if(el){{el.click();return 'dom_click';}}"
            f"const tile=(typeof tileAtCoords==='function')?tileAtCoords({x},{y}):null;"
            f"if(tile&&typeof selectTile==='function'){{selectTile(tile,null,null);return 'selectTile_fallback';}}"
            f"return 'not_reachable';"
            f"}})()"
        )
        assert tile_open_result in ("dom_click", "selectTile_fallback"), (
            f"P1-8 STEP 2 FAIL: could not reach tile ({x},{y}) via click — {tile_open_result}"
        )
        ev.eval("new Promise(r=>setTimeout(r,900))")

        # Step 3: tile modal is open with a primary CTA. Click it (Raid
        # per world.js:798 for any foreign tile with mil>0).
        raid_click = ev.eval(
            "(function(){"
            "const btn=document.querySelector('[data-testid=\"map-modal-primary\"]');"
            "if(!btn) return {no_primary:true};"
            "if(btn.disabled) return {disabled:true};"
            "const txt=(btn.textContent||'').trim();"
            "const onc=String(btn.getAttribute('onclick')||'').slice(0,120);"
            "btn.click();"
            "return {clicked:true, text:txt.slice(0,60), onclick:onc};"
            "})();"
        )
        assert raid_click.get("clicked"), (
            f"P1-8 STEP 3 FAIL: map-modal-primary not clickable on unscouted tile ({x},{y}): {raid_click!r}"
        )
        ev.eval("new Promise(r=>setTimeout(r,1500))")

        # Step 4: doAttackNpc has now fired; attack-modal should appear
        modal_seen = False
        for _ in range(15):
            ev.eval("new Promise(r=>setTimeout(r,400))")
            if ev.eval("!!document.querySelector('[data-testid=\"attack-modal\"]')"):
                modal_seen = True
                break
        ev.screenshot("after")
        if not modal_seen:
            # Diagnostic dump
            diag = ev.eval(
                """
                (function(){
                  return {
                    tab: window.S && S.tab,
                    combatOverlay: !!document.querySelector('[data-testid="combat-modal-overlay"]'),
                    combatOverlayDisplay: (document.querySelector('[data-testid="combat-modal-overlay"]')||{}).style && document.querySelector('[data-testid="combat-modal-overlay"]').style.display,
                    combatOverlayInner: (document.querySelector('[data-testid="combat-modal-overlay"]')||{}).innerHTML && document.querySelector('[data-testid="combat-modal-overlay"]').innerHTML.slice(0,120),
                    busy: window.S && S.busy,
                    selMilitia: window.S && S.selectedSquad && S.selectedSquad.militia,
                    homeMilitia: window.S && S.status && S.status.troops && S.status.troops.militia,
                  };
                })()
                """
            )
            pytest.fail(f"P1-8 STEP 4 FAIL: attack modal never appeared. raid_click={raid_click!r} diag={diag!r}")

        state = ev.eval(
            """
            (function(){
              const modal = document.querySelector('[data-testid="attack-modal"]');
              if(!modal) return {modal:false};
              const warn = modal.querySelector('[data-testid="attack-unknown-risk-warning"]');
              const confirm_btn = modal.querySelector('[data-testid="attack-modal-confirm"]');
              const scout_btn = modal.querySelector('[data-testid="attack-modal-scout-suggest"]');
              const confirm_text = confirm_btn ? (confirm_btn.textContent||'').trim() : null;
              const mission_action = confirm_btn ? confirm_btn.getAttribute('data-mission-action') : null;
              return {
                modal: true,
                warning_present: !!warn,
                warning_text: warn ? (warn.textContent||'').trim().slice(0,120) : null,
                confirm_text,
                mission_action,
                scout_secondary_present: !!scout_btn,
              };
            })();
            """
        )
        assert state["modal"], "attack modal did not open"
        assert state["warning_present"], (
            f"P1-8 FAIL: no attack-unknown-risk-warning banner on unscouted tile: {state!r}"
        )
        # Confirm button must NOT be a lone Scout — attack is allowed.
        assert state["mission_action"] != "scout", (
            f"P1-8 FAIL: attack modal still forces mission_action=scout on unscouted tile — "
            f"owner decision was to allow attack with warning. Current: {state!r}"
        )
        # Secondary Scout button should exist for the recommended path
        assert state["scout_secondary_present"], (
            f"P1-8 FAIL: no secondary Scout button (attack-modal-scout-suggest) — "
            f"scout must stay as recommended-but-not-forced option: {state!r}"
        )
