"""Round-6 P1-8 (owner-decided 2026-07-14): attack without scout is ALLOWED
with a warning banner in the attack modal ("neznámé riziko"). Scout stays as
recommended secondary action, not a hard blocker. Travian analogue: unscouted
attack is legal but the risk is on you.

Harness test:
  1. Boot fresh guest, spawn, wait for a raid target to appear in target_deck.
  2. Trigger openAttackModal on an UNSCOUTED tile.
  3. Assert the modal contains:
     - a data-testid="attack-unknown-risk-warning" banner
     - a data-testid="attack-modal-confirm" that is a Raid button (not Scout-only)
     - a secondary Scout button available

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


@pytest.mark.xdist_group(name="ui_harness")
@pytest.mark.skipif(not _preview_up(), reason="preview :8099 not running")
def test_attack_modal_shows_unknown_risk_warning_when_unscouted_v1() -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_8_attack_no_scout_warning", headless=True) as ev:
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

        # Find an unscouted NPC camp near spawn via the map API
        map_doc = ev.api_get_json(f"/api/game/map?cx=1&cy=0&r=5&player_id={pid}")
        tiles = map_doc.get("tiles", [])
        # Pick an unscouted "npc" tile — fresh spawn always has NPC camps in radius
        candidates = [
            t for t in tiles
            if isinstance(t, dict)
            and str(t.get("type") or t.get("terrain_type") or "").lower() in ("npc", "camp", "npc_camp")
            and not t.get("known")
        ]
        if not candidates:
            # Fallback: any tile not owned by player, not fog
            candidates = [
                t for t in tiles
                if isinstance(t, dict)
                and t.get("x") is not None and t.get("y") is not None
                and not t.get("known")
                and not t.get("unknown")
                and str(t.get("type") or "").lower() != "unknown"
                and str(t.get("occupied_by") or "") != ""  # something's there
            ]
        if not candidates:
            pytest.skip(f"no unscouted NPC target near spawn for {pid} — cannot exercise P1-8")

        tgt = candidates[0]
        x, y = int(tgt["x"]), int(tgt["y"])

        # Ensure some militia so the raid button doesn't gate on empty army
        ev.eval(
            "if(window.S){S.selectedSquad=Object.assign(S.selectedSquad||{},{militia:5});}"
        )

        # Poll for status to be loaded before triggering modal
        for _ in range(10):
            ev.eval("new Promise(r=>setTimeout(r,500))")
            has_status = ev.eval("!!(window.S && window.S.status && window.S.status.village)")
            if has_status:
                break

        # Open the attack modal directly. openAttackModal is async — await it.
        opened = ev.eval(
            f"(async function(){{if(typeof openAttackModal!=='function') return 'no_fn';"
            f" await openAttackModal({x},{y},5); return 'opened';}})()"
        )
        assert opened == "opened", f"could not open attack modal: {opened}"

        # Poll for the modal to appear
        modal_seen = False
        for _ in range(10):
            ev.eval("new Promise(r=>setTimeout(r,400))")
            if ev.eval("!!document.querySelector('[data-testid=\"attack-modal\"]')"):
                modal_seen = True
                break
        ev.screenshot("after")
        if not modal_seen:
            # Diagnostic dump
            diag = ev.eval(
                "(function(){const o=document.querySelector('.combat-modal, .attack-modal, [class*=\"combat\"]');"
                "return {html_head: document.body.innerHTML.slice(0, 300), has_any_combat: !!o};})()"
            )
            pytest.fail(f"attack modal never appeared: {diag}")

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
