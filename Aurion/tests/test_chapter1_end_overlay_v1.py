"""Round-12 R12-D1 (owner: "20min vedený oblouk s KONCEM — Kapitola 1
hotová + 3 otázky s odkazem/mailto").

Harness proof for the chapter-end overlay:
  1. Fresh guest boots play.html.
  2. Seed a synthetic DUNGEON_RESULT victory into S.status.player_feed
     directly (a real dungeon run is a long chain we don't need to prove
     here — the OVERLAY behavior is what R12-D1 owns; the trigger is
     covered by the server-side player_feed_v1 tests).
  3. Trigger the overlay's poll (`chapter1MaybeShow()`).
  4. Assert `[data-testid="chapter1-done-overlay"]` renders with:
      - 3 textareas (chapter1-q1/q2/q3)
      - "Send feedback" primary + "Write later" secondary
      - Send button href becomes a mailto: with radek's address after
        clicking (which populates the current textarea values)
  5. Assert `localStorage.aurion.chapter_1_shown === "1"` after the
     overlay opens (idempotency: fires once per guest).
  6. Assert a second `chapter1MaybeShow()` call does NOT stack a second
     overlay (flag check).

No auto-send. mailto: only opens the client's mail composer — user decides.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="ui_harness")
def test_chapter1_end_overlay_after_dungeon_win_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r12_chapter1_end", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]

        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
            # Ensure the flag is fresh so the overlay CAN fire (prior test
            # runs may have left it set on the same origin).
            f"localStorage.removeItem('aurion.chapter_1_shown');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)

        # STEP 0: helper is loaded + no overlay yet
        has_helper = ev.eval("typeof window.chapter1MaybeShow === 'function'")
        assert has_helper, "R12-D1 STEP 0: chapter1MaybeShow helper not exposed"
        no_overlay_yet = ev.eval("!document.querySelector('[data-testid=\"chapter1-done-overlay\"]')")
        assert no_overlay_yet, "R12-D1 STEP 0: overlay already present before any dungeon win"

        # STEP 1: seed a synthetic DUNGEON_RESULT victory into the client's
        # S.status.player_feed and call the poll. This proves the OVERLAY
        # renders on the trigger — the server-side feed emission is
        # covered by player_feed_v1 tests already in the suite.
        ev.eval("""
        (function(){
          if(!window.S) window.S = {};
          if(!S.status) S.status = {};
          if(!Array.isArray(S.status.player_feed)) S.status.player_feed = [];
          S.status.player_feed.unshift({
            kind: 'DUNGEON_RESULT',
            status: 'completed',
            tick: 100,
            id: 'r12_d1_synthetic_dungeon_win',
            combat_outcome: { verdict: 'Victory' },
            summary: 'You cleared the dungeon.',
          });
          chapter1MaybeShow();
        })();
        """)
        ev.eval("new Promise(r=>setTimeout(r,500))")
        ev.screenshot("overlay_open")

        # STEP 2: overlay + all owner-required parts present
        state = ev.eval(
            """
            (function(){
              const ov = document.querySelector('[data-testid="chapter1-done-overlay"]');
              if(!ov) return {missing:true};
              const q1 = ov.querySelector('[data-testid="chapter1-q1"]');
              const q2 = ov.querySelector('[data-testid="chapter1-q2"]');
              const q3 = ov.querySelector('[data-testid="chapter1-q3"]');
              const send = ov.querySelector('[data-testid="chapter1-send"]');
              const later = ov.querySelector('[data-testid="chapter1-later"]');
              const title = ov.querySelector('[data-testid="chapter1-title"]');
              return {
                q1: !!q1, q2: !!q2, q3: !!q3,
                send: !!send, later: !!later, title: !!title,
                sendHref: send ? send.getAttribute('href') : null,
                titleText: title ? (title.textContent||'').trim().slice(0,60) : null,
              };
            })();
            """
        )
        assert not state.get("missing"), "R12-D1 STEP 2 FAIL: overlay did not render after synthetic victory"
        assert state.get("q1") and state.get("q2") and state.get("q3"), (
            f"R12-D1 STEP 2 FAIL: overlay missing one or more textareas. state={state!r}"
        )
        assert state.get("send") and state.get("later"), (
            f"R12-D1 STEP 2 FAIL: overlay missing send or later button. state={state!r}"
        )
        # Initial href primed with empty answers — must still be a valid mailto
        assert (state.get("sendHref") or "").startswith("mailto:radek.bandas@gmail.com"), (
            f"R12-D1 STEP 3 FAIL: send button href isn't a mailto to owner. sendHref={state.get('sendHref')!r}"
        )

        # STEP 3: type into textareas + click send — href updates with answers
        # and localStorage flag is set.
        ev.eval("""
        (function(){
          const q1 = document.querySelector('[data-testid="chapter1-q1"]');
          const q2 = document.querySelector('[data-testid="chapter1-q2"]');
          const q3 = document.querySelector('[data-testid="chapter1-q3"]');
          if(q1) q1.value = 'combat was fun';
          if(q2) q2.value = 'ui was clunky';
          if(q3) q3.value = 'expedition felt confusing';
        })();
        """)
        ev.eval(
            "(function(){"
            "const b=document.querySelector('[data-testid=\"chapter1-send\"]');"
            "if(b) b.click();"
            "})()"
        )
        # Give the click handler a beat to update href + close
        ev.eval("new Promise(r=>setTimeout(r,600))")

        # STEP 4: flag was set
        flag_set = ev.eval("localStorage.getItem('aurion.chapter_1_shown')")
        assert flag_set == "1", (
            f"R12-D1 STEP 4 FAIL: aurion.chapter_1_shown flag not set after send click. got={flag_set!r}"
        )

        # STEP 5: overlay closed after send
        overlay_gone = ev.eval("!document.querySelector('[data-testid=\"chapter1-done-overlay\"]')")
        assert overlay_gone, "R12-D1 STEP 5 FAIL: overlay did not close after send click"

        # STEP 6: idempotency — second call must NOT re-render the overlay
        ev.eval("chapter1MaybeShow();")
        ev.eval("new Promise(r=>setTimeout(r,300))")
        no_second = ev.eval("!document.querySelector('[data-testid=\"chapter1-done-overlay\"]')")
        assert no_second, (
            "R12-D1 STEP 6 FAIL: overlay re-rendered on second poll — flag guard failed"
        )


@pytest.mark.xdist_group(name="ui_harness")
def test_chapter1_end_overlay_later_button_v1(ui_harness_base_url) -> None:
    """Same scenario but user clicks "Write later" — overlay still closes,
    flag still set (so it doesn't nag on next poll)."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r12_chapter1_end_later", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
            f"localStorage.removeItem('aurion.chapter_1_shown');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)

        ev.eval("""
        (function(){
          if(!S.status) S.status = {};
          if(!Array.isArray(S.status.player_feed)) S.status.player_feed = [];
          S.status.player_feed.unshift({
            kind: 'DUNGEON_RESULT', tick: 50, id: 'r12_d1_later_synthetic',
            combat_outcome: { verdict: 'Victory' },
          });
          chapter1MaybeShow();
        })();
        """)
        ev.eval("new Promise(r=>setTimeout(r,400))")
        assert ev.eval("!!document.querySelector('[data-testid=\"chapter1-done-overlay\"]')"), (
            "R12-D1 later STEP 1: overlay didn't open"
        )

        ev.eval("document.querySelector('[data-testid=\"chapter1-later\"]').click()")
        ev.eval("new Promise(r=>setTimeout(r,400))")
        assert ev.eval("!document.querySelector('[data-testid=\"chapter1-done-overlay\"]')"), (
            "R12-D1 later STEP 2: overlay didn't close after Write later click"
        )
        assert ev.eval("localStorage.getItem('aurion.chapter_1_shown')") == "1", (
            "R12-D1 later STEP 3: flag not set after Write later — overlay would nag again"
        )
