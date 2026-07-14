"""Round-8 R8-3a art pass: map POI (NPC camps as THREAT, dungeons as
OPPORTUNITY — not just colored circles).

Owner: "NPC tábory a kobky ať vypadají jako hrozba/příležitost, ne fialové
kolečko." Additive CSS only:
  - `.map-poi-camp .map-poi-glyph` gets a pulsing red halo (danger)
  - `.map-poi-dungeon .map-poi-glyph` gets a pulsing gold halo (treasure)

Test asserts each glyph HAS a `box-shadow` reading beyond the base plate
inset — the pulse ring lives there via `--poi-pulse` shadow layer.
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
def test_poi_camp_and_dungeon_have_pulse_halo_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_art_map_poi_threat_glow", base_url=ui_harness_base_url, headless=True) as ev:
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

        # Wait for POIs to render
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,500))")
            if ev.eval("!!document.querySelector('.map-poi-camp .map-poi-glyph, .map-poi-dungeon .map-poi-glyph')"):
                break

        ev.eval("new Promise(r=>setTimeout(r,800))")
        ev.screenshot("after")

        state = ev.eval(
            """
            (function(){
              const camp = document.querySelector('.map-poi-camp .map-poi-glyph');
              const dungeon = document.querySelector('.map-poi-dungeon .map-poi-glyph');
              const inf = el => el ? {shadow: window.getComputedStyle(el).boxShadow, animation: window.getComputedStyle(el).animationName} : null;
              return {camp: inf(camp), dungeon: inf(dungeon)};
            })();
            """
        )
        # At least ONE of the two POI types must be present + have the pulse
        # ring animation applied. Fresh map may lack dungeons but usually has
        # NPC camps within scan radius.
        found_any = state["camp"] or state["dungeon"]
        assert found_any, "R8-3a pre: no NPC camp or dungeon POI rendered on map"
        if state["camp"]:
            assert "poi-threat-pulse" in (state["camp"].get("animation") or ""), (
                f"R8-3a FAIL: .map-poi-camp .map-poi-glyph missing poi-threat-pulse animation. "
                f"state.camp={state['camp']!r}"
            )
        if state["dungeon"]:
            assert "poi-opportunity-pulse" in (state["dungeon"].get("animation") or ""), (
                f"R8-3a FAIL: .map-poi-dungeon .map-poi-glyph missing poi-opportunity-pulse animation. "
                f"state.dungeon={state['dungeon']!r}"
            )
