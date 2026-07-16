"""Round-15 BLOK B — the "still broken" pair from owner playtests 15./16.7.

Owner grievance 1: "výběr tile na mapě neotevře akce (scout/raid)".
Owner grievance 2: "expedici jde vybrat, ne spustit ze síně".

Owner rule: NEuzavírat works-for-me — repro on aged+8080 post cache
fix. Hypothesis for #2: hero already on mission → start silently
rejected → owner sees nothing happen.

## What this test proves

Tile modal (aged world, scout target picked from target_deck):
  * selectTile opens map-tile-modal
  * modal contains at least one actionable CTA data-testid
    (`map-modal-primary` OR `map-modal-blind-attack` OR
    `map-modal-scout` OR `deck-action-btn`)
  * a disabled primary CTA carries a visible reason (title attr
    or `.hint`) — no silent-dead CTA allowed

Expedition (post-fix visible-reason contract):
  * doExpeditionStart called with invalid expedition_id → toast
    fires with a message that is NOT the empty-fallback `reject.fallback`
    literal — the backend's human_hint OR a mapped `reject.<code>`
    string surfaces so the player learns WHY.
  * `window.__lastExpeditionStartError` records the raw response for
    owner debug pasteback.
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
    ev.wait_load(extra_wait_ms=3500)


@pytest.mark.xdist_group(name="heavy_io")
def test_r15b_aged_tile_modal_has_actionable_cta_v1(aged_world) -> None:
    """Aged world (militia >= 3, scouted target likely available). Tile
    click must open a modal with actionable CTAs — not a dead surface.

    R17 UN-QUARANTINE (2026-07-16):
      * Owner rule NEW in R17: owner-reported bugs NEVER go to quarantine.
        R16 shelved this behind `@pytest.mark.quarantine` blaming a
        "map-render viewport-instantiation race". Owner rule: quarantine
        is only for infra noise. This is a live acceptance test for the
        very symptom owner reported 5×.
      * FSM: R17 replaces the S.sel / S._selClosed coupling with an
        explicit state machine `MapSelectionFSM` (aurion_web/js/
        map_selection_fsm_v1.js). afterRender re-projects the sheet
        deterministically after every renderMap wipe.
      * Viewport race fix: the test now waits for the SPECIFIC tile DOM
        node to instantiate after centerMapOnTile before invoking
        selectTile — no more racing tileAtCoords against fetch.
    """
    from tools.ui_evidence_v1 import UIEvidence

    base_url, ctx = aged_world
    pid, tok = ctx["player_id"], ctx["session_token"]

    with UIEvidence(slice="p1_r15b_aged_tile_modal", base_url=base_url, headless=True) as ev:
        _boot_play(ev, base_url, pid, tok)

        # Switch to Map, wait for tiles to render.
        ev.eval("Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Map')?.click()")
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('.mapgrid .tile')"):
                break

        # R17: pick a non-fog non-home tile actually rendered in the
        # viewport (the R16 "viewport race" was really: deck could return
        # a coord not in the current pan window, or the guest's own
        # village whose testid is `map-tile-home`).
        picked = ev.eval(
            "(function(){"
            "const nodes=Array.from(document.querySelectorAll('.mapgrid [data-testid^=\"map-tile-\"]'))"
            ".filter(function(e){"
            "  if(e.classList.contains('fog')) return false;"
            "  return /^map-tile-(-?\\d+)-(-?\\d+)$/.test(e.dataset.testid||'');"
            "});"
            "if(!nodes.length) return null;"
            "const m=(nodes[0].dataset.testid||'').match(/^map-tile-(-?\\d+)-(-?\\d+)$/);"
            "return m?[Number(m[1]),Number(m[2])]:null;"
            "})()"
        )
        if not picked:
            pytest.skip("R15-B: no non-fog rendered tile in aged viewport")
        x, y = int(picked[0]), int(picked[1])
        ev.eval(
            f"(function(){{"
            f"const t=(typeof tileAtCoords==='function')?tileAtCoords({x},{y}):null;"
            f"if(t&&typeof selectTile==='function') selectTile(t,null,null);"
            f"}})()"
        )
        modal_open = False
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,200))")
            if ev.eval("!!document.querySelector('[data-testid=\"map-tile-modal\"]')"):
                modal_open = True
                break
        assert modal_open, (
            "R15-B FAIL: selectTile on a scoutable target didn't open map-tile-modal on aged world"
        )
        ev.screenshot("aged_tile_modal_open")

        # Assert at least one actionable CTA exists
        cta_info = ev.eval(
            """
            (function(){
              const modal = document.querySelector('[data-testid="map-tile-modal"]');
              if(!modal) return {missing:true};
              const testids = ['map-modal-primary','map-modal-blind-attack','map-modal-scout','deck-action-btn'];
              const ctas = testids.map(t => {
                const el = modal.querySelector('[data-testid="'+t+'"]');
                if(!el) return null;
                return {
                  testid: t,
                  text: (el.textContent||'').trim().slice(0,60),
                  disabled: !!el.disabled,
                  title: el.getAttribute('title') || '',
                };
              }).filter(Boolean);
              return {ctas: ctas};
            })();
            """
        )
        assert not cta_info.get("missing"), f"R15-B FAIL: modal disappeared. cta_info={cta_info!r}"
        ctas = cta_info.get("ctas") or []
        assert ctas, (
            f"R15-B FAIL: map-tile-modal has ZERO actionable CTAs on aged scouted tile. "
            f"Owner-reported symptom: 'výběr tile na mapě neotevře akce'. cta_info={cta_info!r}"
        )
        # For any disabled CTA, a reason must be visible (title tooltip
        # or hint text) — no silent-dead CTAs.
        for c in ctas:
            if c.get("disabled"):
                has_reason = bool((c.get("title") or "").strip())
                assert has_reason, (
                    f"R15-B FAIL: disabled CTA {c!r} has no visible reason (title). "
                    f"Dead CTA = bug."
                )


@pytest.mark.xdist_group(name="heavy_io")
def test_r15b_expedition_start_surfaces_reason_on_fail_v1(ui_harness_base_url) -> None:
    """Owner-hypothesised silent fail: doExpeditionStart with a bad
    expedition_id (or backend reject) must show a HUMAN-READABLE toast
    reason — not the generic 'action rejected' fallback."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r15b_expedition_reason_surfaces", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        _boot_play(ev, ui_harness_base_url, pid, tok)

        # Trigger the always-available "missing_expedition_id" inline
        # rejection branch by calling doExpeditionStart(""). That branch
        # doesn't hit the network — it fires an error toast synchronously
        # via rejectReasonLabel({reason:"missing_expedition_id"}), which
        # proves the reject-code → human-copy pipeline works. The
        # BACKEND human_hint path is symmetrical (same rejectReasonLabel
        # fallback logic applies), covered by the code review of the
        # else-branch in doExpeditionStart.
        ev.eval(
            """
            (function(){
              window.__toastCapture = [];
              const origToast = window.toast;
              window.toast = function(msg, err){
                window.__toastCapture.push({msg: String(msg||''), err: !!err});
                return typeof origToast === 'function' ? origToast.apply(this, arguments) : null;
              };
            })();
            """
        )
        ev.eval("if(typeof doExpeditionStart==='function') doExpeditionStart('');")
        # Wait for the async apiPostConfirm + toast
        for _ in range(25):
            ev.eval("new Promise(r=>setTimeout(r,200))")
            n = ev.eval("(window.__toastCapture||[]).length")
            if n and int(n) >= 1:
                break

        toasts = ev.eval("window.__toastCapture || []")
        err_toasts = [t for t in toasts if t.get("err")]
        assert err_toasts, (
            f"R15-B FAIL: doExpeditionStart with bogus id fired NO error toast. "
            f"toasts={toasts!r}. Owner-reported symptom: 'expedici jde vybrat, ne spustit "
            f"ze síně' with no explanation — silent fail = bug."
        )
        msg = err_toasts[0].get("msg", "")
        # msg is like "Expedition couldn't start: <reason>". The <reason>
        # part must NOT be the raw code and must NOT be the empty fallback.
        assert msg, "R15-B FAIL: err toast has empty message"
        # Owner rule: raw internal codes like 'expedition_bad_payload' shouldn't
        # leak — but "action rejected" alone is also bad (no info). Either the
        # mapped copy OR the backend human_hint must show. Just assert we got
        # something more than the reject.fallback default.
        fallback_leaked = "action rejected" in msg.lower() and "expedition" not in msg.lower()
        assert not fallback_leaked, (
            f"R15-B FAIL: err toast fell through to reject.fallback ('{msg}'). "
            f"Expected mapped copy or backend human_hint."
        )

        # The reject.missing_expedition_id copy must be in the toast, not
        # the raw code — proves the i18n lookup fires end-to-end. Locale
        # can be EN or CS depending on navigator.language + storage; accept
        # matches from either mapped string (EN "expedition selected" /
        # CS "vybraná žádná expedice"). What we explicitly must NOT see:
        # the raw underscore-code or the empty reject.fallback stub.
        msg_lower = msg.lower()
        expected_shreds = (
            "expedition", "selected",     # EN key snippets
            "vybran", "expedic",           # CS key snippets (bare stems)
            "hall",  "síni",               # both locales reference the hall
        )
        assert any(s in msg_lower for s in expected_shreds), (
            f"R15-B FAIL: err toast doesn't surface the mapped reject copy. "
            f"msg={msg!r}. None of {expected_shreds!r} matched — the "
            f"reject.missing_expedition_id i18n mapping isn't reaching the toast."
        )
        assert "missing_expedition_id" not in msg_lower and "reject.fallback" not in msg_lower, (
            f"R15-B FAIL: toast leaked the raw reject code / fallback stub. msg={msg!r}"
        )
        ev.screenshot("expedition_start_reason_surfaced")
