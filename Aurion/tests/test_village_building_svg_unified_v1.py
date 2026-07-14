"""Round-10 R10-2b (owner ANO — extends art-unify): village building
glyphs unified to SVG data-URIs (was emoji ::after content). Same visual
language as map terrain SVG (R10-2) and unit silhouettes (R8-3c).
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="ui_harness")
def test_village_glyphs_use_svg_not_emoji_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r10_village_svg_unified", base_url=ui_harness_base_url, headless=True) as ev:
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
        ev.eval("Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Village')?.click()")
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,400))")
            if ev.eval("!!document.querySelector('.village-slot.bld-sil-hq, .village-slot.bld-sil-barracks, .village-slot.bld-sil-farm')"):
                break

        ev.eval("new Promise(r=>setTimeout(r,600))")
        ev.screenshot("after_desktop")

        state = ev.eval(
            """
            (function(){
              const bids = ['hq','barracks','farm','warehouse','lumberyard','clay_pit','iron_mine','crop_field','wall','workshop','granary','market'];
              const out = {};
              for (const b of bids){
                const el = document.querySelector('.village-slot.bld-sil-' + b);
                if (!el){ out[b] = {present:false}; continue; }
                const cs = window.getComputedStyle(el, '::after');
                out[b] = {
                  present: true,
                  content: cs.getPropertyValue('content') || '',
                  bg: cs.getPropertyValue('background-image') || '',
                };
              }
              return out;
            })();
            """
        )

        emoji_glyphs = {"🏰", "🏠", "⚔️", "📦", "🌾", "🪓", "🧱", "⛏️", "🛡️", "⚒️", "🌽", "⚖️", "⚔", "📦", "⚒", "⛏", "🛡"}
        found_any = False
        for bid, info in state.items():
            if not info.get("present"):
                continue
            found_any = True
            assert "data:image/svg+xml" in info["bg"], (
                f"R10-2b FAIL: building '{bid}' still not SVG. bg={info['bg']!r} content={info['content']!r}"
            )
            for e in emoji_glyphs:
                assert e not in info["content"], (
                    f"R10-2b FAIL: building '{bid}' still uses emoji {e!r} in content"
                )

        assert found_any, f"R10-2b pre: no building slots found in DOM. state={state!r}"

        ev.set_viewport("mobile")
        ev.eval("new Promise(r=>setTimeout(r,500))")
        ev.screenshot("after_mobile")
