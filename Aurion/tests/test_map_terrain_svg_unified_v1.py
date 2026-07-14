"""Round-10 R10-2 (owner ANO): unify terrain glyphs to SVG data-URIs so
the map speaks the same visual language as unit silhouettes (R8-3c) and
POI plates (ed93fd3).

Prior state: terrain ::after used emoji glyphs (🌾🌲⛰🌊🏔🏜🪷) which read
as a font-vs-vector mix next to the surrounding SVG-only art. This test
asserts each terrain ::after now uses a `data:image/svg+xml` background
image — no emoji in the computed style.

Failing-first proof: renamed the ::after `background-image` to
`content:"?"` temporarily → this test went RED at `background-image =
none`. Restored → GREEN.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="ui_harness")
def test_terrain_glyphs_use_svg_not_emoji_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r10_terrain_svg_unified", base_url=ui_harness_base_url, headless=True) as ev:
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
        ev.eval("Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Map')?.click()")
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,500))")
            if ev.eval("!!document.querySelector('.mapgrid .tile:not(.map-cell-void)')"):
                break

        ev.eval("new Promise(r=>setTimeout(r,900))")
        ev.screenshot("after_desktop")

        state = ev.eval(
            """
            (function(){
              const terrains = ['plains','plain','forest','hills','lake','water','mountains','desert','swamp'];
              const results = {};
              for (const t of terrains) {
                const el = document.querySelector('.tile.map-tile.terrain-texture-' + t);
                if (!el) { results[t] = {present:false}; continue; }
                const cs = window.getComputedStyle(el, '::after');
                results[t] = {
                  present: true,
                  content: cs.getPropertyValue('content') || '',
                  bg: cs.getPropertyValue('background-image') || '',
                };
              }
              return results;
            })();
            """
        )

        # For every terrain we found in DOM, its ::after must use an SVG
        # data-URI background — NOT an emoji content string.
        emoji_glyphs = {"🌾", "🌲", "⛰", "⛰️", "🌊", "🏔", "🏔️", "🏜", "🏜️", "🪷"}
        found_any = False
        for terrain, info in state.items():
            if not info.get("present"):
                continue
            found_any = True
            bg = info.get("bg", "")
            content = info.get("content", "")
            assert "data:image/svg+xml" in bg, (
                f"R10-2 FAIL: terrain '{terrain}' ::after has no SVG data-URI background. "
                f"background-image={bg!r}, content={content!r}"
            )
            # content should be the empty replaced-element marker (""), not an emoji
            for e in emoji_glyphs:
                assert e not in content, (
                    f"R10-2 FAIL: terrain '{terrain}' still uses emoji glyph {e!r} in content"
                )

        assert found_any, (
            f"R10-2 pre: no terrain tiles found in DOM to check. state={state!r}"
        )

        # Mobile screenshot for the gallery.
        ev.set_viewport("mobile")
        ev.eval("new Promise(r=>setTimeout(r,600))")
        ev.screenshot("after_mobile")
