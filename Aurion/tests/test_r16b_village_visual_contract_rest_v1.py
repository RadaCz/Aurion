"""Round-16 BLOK B — village visual contract rules 2 / 3 / 5.

R15 BLOK D shipped rules 1 (no ghost silhouette) + 4 (no floating
labels). R16 BLOK B closes the remaining three:

  2. One recommended next-slot highlighted (not all buildable slots).
  3. Tooltips max 1 — dismisses on hover-out + re-render.
  5. Composition fits 1280×800 without clipping / horizontal scroll.
"""

from __future__ import annotations

import pytest


def _boot_play(ev, base_url, pid, tok):
    ev.set_viewport("desktop_hd")  # 1920×1080 by default
    ev.goto("/play.html")
    ev.eval(
        f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
        f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
    )
    ev.goto("/play.html")
    ev.wait_load(extra_wait_ms=3000)
    ev.eval("if(typeof switchTab==='function') switchTab('village');")
    ev.eval("new Promise(r=>setTimeout(r,1500))")


@pytest.mark.ui_harness
@pytest.mark.xdist_group(name="heavy_io")
def test_r16b_rule2_only_one_recommended_slot_v1(ui_harness_base_url) -> None:
    """Rule 2: exactly one slot in the whole village should carry the
    "recommended next-slot" highlight. Previously `slot-build-hint` was
    applied to EVERY buildable field slot — 18 gold highlights instead
    of one. Owner's "1 recommendation, not 18"."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="r16b_rule2_single_highlight", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        _boot_play(ev, ui_harness_base_url, pid, tok)

        # Count broadcasted `slot-build-hint` and canonical `slot-quest-target`
        counts = ev.eval(
            """
            (function(){
              return {
                buildHint: document.querySelectorAll('.slot-build-hint').length,
                questTarget: document.querySelectorAll('.slot-quest-target').length,
              };
            })();
            """
        )
        # Rule 2: broadcast slot-build-hint must be ZERO (retired).
        # The single recommendation, if any, uses slot-quest-target (0 or 1).
        assert counts.get("buildHint", -1) == 0, (
            f"R16-B rule 2 FAIL: `.slot-build-hint` present on {counts.get('buildHint')} slots. "
            f"Retired in R16-B; use `.slot-quest-target` on the single recommended slot only."
        )
        qt = counts.get("questTarget", -1)
        assert qt in (0, 1), (
            f"R16-B rule 2 FAIL: expected 0 or 1 `.slot-quest-target`, got {qt}. "
            f"Owner rule: max ONE recommended slot at a time."
        )
        ev.screenshot("village_rule2_single_highlight")


@pytest.mark.ui_harness
@pytest.mark.xdist_group(name="heavy_io")
def test_r16b_rule3_tooltip_max_one_visible_v1(ui_harness_base_url) -> None:
    """Rule 3: at most one `.parcel-tip` visible at a time — CSS
    gates tips on :hover / .sel / :focus-within of the owning
    `.village-slot`. This test drives a hover-swap and asserts only
    one visible tip at any observed moment."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="r16b_rule3_tooltip_max_one", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        _boot_play(ev, ui_harness_base_url, pid, tok)

        # Rule 3 is a STEADY-STATE contract ("at most one tip visible"), but `.parcel-tip` fades over a
        # 140ms opacity transition. A fixed-wait opacity sample can catch the outgoing tip mid-fade — and
        # under headless animation-clock throttling that fade barely advances, so a just-deselected tip
        # still reads opacity>0.1. Kill the transition so computed opacity reflects the steady state we
        # actually assert on (verified live: with transitions off, exactly the selected slot's tip shows).
        ev.eval(
            "(function(){var s=document.getElementById('__r16b_notrans')||document.createElement('style');"
            "s.id='__r16b_notrans';s.textContent='.village-slot .parcel-tip{transition:none !important;}';"
            "document.head.appendChild(s);})()"
        )

        # Find two distinct village slots
        slot_ids = ev.eval(
            "Array.from(document.querySelectorAll('.village-slot')).slice(0,3).map(s => s.dataset.bid).filter(Boolean)"
        )
        if not slot_ids or len(slot_ids) < 2:
            pytest.skip("R16-B rule 3: <2 village slots rendered, cannot test swap")

        # Simulate hover on first slot, count visible tips, then second, count again.
        # `.parcel-tip` display is opacity-gated; a visible tip has computed opacity > 0.
        def _count_visible_tips() -> int:
            return int(ev.eval(
                """
                (function(){
                  const tips = document.querySelectorAll('.village-slot .parcel-tip');
                  let visible = 0;
                  tips.forEach(t => {
                    const cs = getComputedStyle(t);
                    if (parseFloat(cs.opacity) > 0.1) visible++;
                  });
                  return visible;
                })();
                """
            ))

        # Force hover state on first slot via `.sel` class (which the CSS also gates on)
        ev.eval(
            f"(function(){{"
            f"document.querySelectorAll('.village-slot').forEach(s => s.classList.remove('sel'));"
            f"const s = document.querySelector('.village-slot[data-bid=\"{slot_ids[0]}\"]');"
            f"if(s) s.classList.add('sel');"
            f"}})()"
        )
        ev.eval("new Promise(r=>setTimeout(r,200))")
        n1 = _count_visible_tips()
        # Swap to second slot
        ev.eval(
            f"(function(){{"
            f"document.querySelectorAll('.village-slot').forEach(s => s.classList.remove('sel'));"
            f"const s = document.querySelector('.village-slot[data-bid=\"{slot_ids[1]}\"]');"
            f"if(s) s.classList.add('sel');"
            f"}})()"
        )
        ev.eval("new Promise(r=>setTimeout(r,200))")
        n2 = _count_visible_tips()
        # Clear selection to simulate re-render / hover-out
        ev.eval("document.querySelectorAll('.village-slot').forEach(s => s.classList.remove('sel'));")
        ev.eval("new Promise(r=>setTimeout(r,400))")
        n_clear = _count_visible_tips()

        assert n1 <= 1, f"R16-B rule 3 FAIL: {n1} tips visible after selecting slot 1 (max 1)"
        assert n2 <= 1, f"R16-B rule 3 FAIL: {n2} tips visible after selecting slot 2 (max 1)"
        assert n_clear == 0, (
            f"R16-B rule 3 FAIL: {n_clear} tips still visible after clearing selection — "
            f"tooltip didn't dismiss on re-render/hover-out. Owner symptom: sticky 'Lumberyard #3'."
        )
        ev.screenshot("village_rule3_tooltip_dismiss")


@pytest.mark.ui_harness
@pytest.mark.xdist_group(name="heavy_io")
def test_r16b_rule5_1280x800_no_horizontal_clip_v1(ui_harness_base_url) -> None:
    """Rule 5: composition fits 1280×800 — no horizontal scroll on
    the body, no primary village-scene element clipped off-viewport.

    This is a floor check (body scrollWidth <= viewport width + tiny
    subpixel tolerance); a comprehensive audit of every panel's
    composition is R17 design pass scope."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="r16b_rule5_1280x800", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        ev.set_viewport("desktop")  # 1280x800 per harness preset
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)
        ev.eval("if(typeof switchTab==='function') switchTab('village');")
        ev.eval("new Promise(r=>setTimeout(r,1500))")

        info = ev.eval(
            """
            (function(){
              const w = window.innerWidth;
              const bodyW = document.body.scrollWidth;
              const htmlW = document.documentElement.scrollWidth;
              return {viewport: w, bodyScroll: bodyW, htmlScroll: htmlW};
            })();
            """
        )
        vp = int(info.get("viewport") or 0)
        body_w = int(info.get("bodyScroll") or 0)
        # Allow 2px subpixel tolerance; any real overflow (a floating widget
        # off the right edge) will be tens of pixels.
        assert body_w <= vp + 2, (
            f"R16-B rule 5 FAIL: body scrollWidth {body_w}px exceeds viewport {vp}px — "
            f"horizontal scroll present at 1280×800. Owner rule: composition fits 1280×800."
        )
        ev.screenshot("village_rule5_1280x800")
