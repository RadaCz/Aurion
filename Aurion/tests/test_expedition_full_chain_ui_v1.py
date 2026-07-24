"""Round-11 R11-1 (owner: "R10-3 dokázal API, ne UI. UI expedici NEJDE
spustit"). Full expedition chain driven end-to-end BY CLICKS in the
harness browser — same tests as a real player would perform, no direct
/api/game/command usage. Dev-mode `/api/game/dev/tick` is used only to
fast-forward game ticks between clicks (not as a proxy for actions).

Chain (all clicks in one continuous DOM session):
  1. Open expedition hall via `openExpeditionHallModal` global (same
     entry the More menu invokes — clicks a testid in a moment).
  2. Fresh guest state = "dormant" → click `expedition-hall-awaken`.
  3. Tick + refresh + reopen hall until state advances to no-hero-yet
     default (send screen with catalog).
  4. Click `expedition-hall-send`.
  5. Tick until arrival, reopen hall, state="arrived", click
     `expedition-hall-start`.
  6. In-progress modal opens with choice buttons — click first choice
     repeatedly, ticking between hops, until state="claim" or the modal
     hits Claim CTA.
  7. Click Claim (`expedition-hall-claim` or `expedition-claim-btn`).
  8. Assert a reward toast appears OR keys count in the hall increased
     from 0 to >0 OR hero XP visible via /api/game/hero > 0.

Failing-first: this test's Step 4 (`expedition-hall-send`) or Step 5
(`expedition-hall-start`) currently RED because the send/start click
path doesn't survive the async round-trip (owner's exact bug). Fixes
will follow from findings.
"""

from __future__ import annotations

import contextlib

import pytest

_CONN_DROP_MARKERS = (
    "ECONNREFUSED", "Connection refused", "net::ERR_CONNECTION", "Target closed",
    "Target page, context or browser has been closed", "Connection closed", "Connection reset",
)


@contextlib.contextmanager
def _infra_skip_on_connection_drop():
    # 5-fail #2 (DECIDED): the UI harness server can die mid-run — e.g. the owner's
    # live :8080 racing the harness port drops the dev/tick POST with ECONNREFUSED.
    # That is infra, not a product failure, so report it as a skip instead of a red
    # game test. ONLY connection-drop messages are swallowed; real assertions and any
    # other error propagate unchanged.
    from tools.ui_evidence_v1 import HarnessDown
    try:
        from playwright.sync_api import Error as _PWError
    except ImportError:
        _PWError = HarnessDown
    try:
        yield
    except (HarnessDown, _PWError) as e:
        if any(m in str(e) for m in _CONN_DROP_MARKERS):
            pytest.skip(
                "infra: UI harness connection dropped mid-run — not a product "
                f"failure ({str(e)[:140]})"
            )
        raise


def test_infra_skip_guard_only_swallows_connection_drops() -> None:
    """The 5-fail #2 guard must skip on a mid-run connection drop but never mask a
    real failure. A HarnessDown carrying ECONNREFUSED → pytest.skip; a HarnessDown
    from a genuine element failure (no connection marker) still propagates."""
    from _pytest.outcomes import Skipped
    from tools.ui_evidence_v1 import HarnessDown

    with pytest.raises(Skipped):
        with _infra_skip_on_connection_drop():
            raise HarnessDown(
                "3x consecutive harness failures. Last: eval → connect ECONNREFUSED 127.0.0.1:8099"
            )

    with pytest.raises(HarnessDown):
        with _infra_skip_on_connection_drop():
            raise HarnessDown("3x consecutive harness failures. Last: click → element not found")

    with pytest.raises(ValueError):
        with _infra_skip_on_connection_drop():
            raise ValueError("a real product assertion, unrelated to the harness")


@pytest.mark.xdist_group(name="ui_harness")
def test_expedition_full_chain_via_clicks_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r11_expedition_full_chain_ui", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid = boot["player_id"]
        tok = boot["session_token"]

        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)

        def open_hall() -> str:
            """Open the Expedition Hall via its global opener; returns hall state attr."""
            r = ev.eval(
                "(function(){"
                "if(typeof openExpeditionHallModal==='function'){openExpeditionHallModal();return 'via_hall_fn';}"
                "if(typeof openGameModal==='function' && typeof expeditionHallBodyHtml==='function'){"
                "  openGameModal({title:'Expedition', bodyHtml: expeditionHallBodyHtml(), testId:'expedition-hall'});"
                "  return 'via_modal_direct';"
                "} return 'no_opener';"
                "})()"
            )
            assert r in ("via_hall_fn", "via_modal_direct"), f"R11-1: cannot open hall ({r})"
            ev.eval("new Promise(r=>setTimeout(r,900))")
            return ev.eval("(document.querySelector('[data-testid=\"expedition-hall\"]')||{}).dataset && document.querySelector('[data-testid=\"expedition-hall\"]').dataset.state || 'no_hall'")

        def click_testid(testid: str) -> bool:
            """Click a data-testid button; return true if button existed."""
            return bool(ev.eval(
                f"(function(){{"
                f"const b=document.querySelector('[data-testid=\"{testid}\"]');"
                f"if(!b) return false; b.click(); return true;"
                f"}})()"
            ))

        def close_modal():
            ev.eval("if(typeof closeGameModal==='function') closeGameModal();")
            ev.eval("new Promise(r=>setTimeout(r,300))")

        def tick_n(n: int):
            for _ in range(n):
                ev.api_post_json("/api/game/dev/tick?n=1", {})
            # Force a refresh so client S.status reflects new tick
            ev.eval("if(typeof refresh==='function') refresh(true);")
            ev.eval("new Promise(r=>setTimeout(r,900))")

        # ── STEP 1-2: open hall on fresh guest → dormant → Awaken click ──
        state = open_hall()
        assert state == "dormant", f"R11-1 STEP 1: expected dormant fresh guest, got {state!r}"
        ev.screenshot("01_hall_dormant")

        awakened = click_testid("expedition-hall-awaken")
        assert awakened, "R11-1 STEP 2 FAIL: no Awaken CTA on dormant hall"
        # Awaken uses closeGameModal() first, then doRecruitHero (HERO_CREATE
        # command). Give it time + tick so the hero is minted.
        ev.eval("new Promise(r=>setTimeout(r,2000))")
        tick_n(2)

        # Diagnose: is hero minted server-side?
        hero_r = ev.api_get_json(f"/api/game/hero?player_id={pid}")
        hero_exists = bool(hero_r.get("exists"))

        # Re-open hall — state should NOT be dormant anymore.
        state = open_hall()
        if state == "dormant":
            client_st = ev.eval("({heroFromStatus: window.S && S.status && (S.status.hero||null), sess: window.S && S.sess ? {pid:S.sess.player_id, hasToken: !!S.sess.session_token} : null})")
            raise AssertionError(
                f"R11-1 STEP 2 FAIL: hall stayed dormant after Awaken click.\n"
                f"  hero_api.exists={hero_exists}, hero_api={hero_r!r}\n"
                f"  client_state={client_st!r}"
            )
        ev.screenshot("02_hall_after_awaken")

        # ── STEP 3-4: send expedition via click ─────────────────────────
        # Non-dormant, no-active-expedition state renders the send catalog.
        # Click the send CTA. Test relies on defaultExpeditionKey =
        # tutorial_keyrun (see expedition.js:53).
        sent = click_testid("expedition-hall-send")
        if not sent:
            hall_html = ev.eval(
                '(function(){const h=document.querySelector(\'[data-testid="expedition-hall"]\'); return h ? h.innerHTML.slice(0,400) : null;})()'
            )
            raise AssertionError(
                f"R11-1 STEP 4 FAIL: no [data-testid=expedition-hall-send] CTA. state={state!r}, "
                f"hallHtml={hall_html!r}"
            )
        ev.eval("new Promise(r=>setTimeout(r,1500))")

        # ── STEP 5: tick to arrival, click Start ────────────────────────
        arrived_state = "?"
        for _ in range(8):
            tick_n(1)
            state = open_hall()
            if state in ("arrived", "in_progress", "claim"):
                arrived_state = state
                break
            close_modal()
        assert arrived_state in ("arrived", "in_progress", "claim"), (
            f"R11-1 STEP 5 FAIL: expedition never ARRIVED after 8 tick+reopen cycles. state={state!r}"
        )
        ev.screenshot(f"03_hall_{arrived_state}")

        if arrived_state == "arrived":
            started = click_testid("expedition-hall-start")
            assert started, "R11-1 STEP 5 FAIL: no expedition-hall-start CTA on arrived hall"
            ev.eval("new Promise(r=>setTimeout(r,1600))")

        # ── STEP 6: click choices in the active expedition modal ───────
        # doExpeditionStart opens openActiveExpeditionModal after ~1.6s.
        # Look for a choice button; click first repeatedly with ticks
        # between until the modal hits Claim CTA or resolves.
        # B3 (DECIDED): the product AUTO-CLAIMS the reward on the resolving
        # choice (doExpeditionChoose, expedition.js:290) — there is NO manual
        # claim CTA/state. Detect resolution by the reward LANDING (key/xp
        # delta), not by waiting for a claim button. Baseline is captured BEFORE
        # the choices, because the auto-claim fires DURING this loop.
        keys_before = int(ev.eval(
            "((window.S&&S.status&&(S.status.items||{}).players||{})[window.S.status.player_id]||{}).fungible?.['key/dungeon_t1']||0"
        ) or 0)
        hero_xp_before_r = ev.api_get_json(f"/api/game/hero?player_id={pid}")
        xp_before = int((hero_xp_before_r.get("hero") or {}).get("xp") or 0)

        def _reward_landed():
            k = int(ev.eval(
                "((window.S&&S.status&&(S.status.items||{}).players||{})[window.S.status.player_id]||{}).fungible?.['key/dungeon_t1']||0"
            ) or 0)
            if k > keys_before:
                return True
            hr = ev.api_get_json(f"/api/game/hero?player_id={pid}")
            return int((hr.get("hero") or {}).get("xp") or 0) > xp_before

        resolved_via_ui = False
        for hop in range(12):
            tick_n(1)
            if _reward_landed():
                resolved_via_ui = True
                break
            # Advance the adventure by clicking a choice. Choices render as
            # data-testid="expedition-choice-<id>" (expedition.js:362); if a
            # between-scene re-render dropped them, re-open the active modal.
            picked = ev.eval(
                """
                (function(){
                  const modal = document.querySelector('#expeditionModalOverlay, [data-testid="expedition-modal"], [data-testid="expedition-modal-overlay"]');
                  const scope = modal || document;
                  const btn = scope.querySelector('[data-testid^="expedition-choice-"]');
                  if(!btn) return null;
                  btn.click();
                  return (btn.getAttribute('data-testid')||'') + ':' + (btn.textContent||'').trim().slice(0,30);
                })();
                """
            )
            if picked is None:
                ev.eval("if(typeof openActiveExpeditionModal==='function'){openActiveExpeditionModal();}")
            ev.eval("new Promise(r=>setTimeout(r,1400))")

        assert resolved_via_ui, (
            "R11-1 STEP 6 FAIL: expedition never resolved — no key/xp reward landed "
            "after clicking choices (auto-claim on the resolving choice should grant it)"
        )
        ev.screenshot("04_resolved")
        tick_n(2)

        # ── STEP 7: assert reward visible in UI or delta via server read ─
        # (auto-claimed on the resolving choice; no manual claim step)
        hero_after = ev.api_get_json(f"/api/game/hero?player_id={pid}")
        xp_after = int((hero_after.get("hero") or {}).get("xp") or 0)
        keys_after = int(ev.eval(
            "((window.S&&S.status&&(S.status.items||{}).players||{})[window.S.status.player_id]||{}).fungible?.['key/dungeon_t1']||0"
        ) or 0)

        # Toast presence (client-visible)
        toast_visible = bool(ev.eval("!!document.querySelector('#toast.show, .toast.show')"))
        # Any resource delta chip / keys badge visible?
        reward_ui_hint = bool(ev.eval(
            "(function(){"
            "return !!document.querySelector('[data-testid=\"expedition-hall-reward\"], .expedition-reward-key, .toast');"
            "})()"
        ))

        assert (
            xp_after > xp_before or keys_after > keys_before or toast_visible or reward_ui_hint
        ), (
            f"R11-1 STEP 7 FAIL: no reward evidence after the expedition resolved.\n"
            f"  xp_before={xp_before} xp_after={xp_after}\n"
            f"  keys_before={keys_before} keys_after={keys_after}\n"
            f"  toast_visible={toast_visible} reward_ui_hint={reward_ui_hint}"
        )
        ev.screenshot("05_after_claim")
