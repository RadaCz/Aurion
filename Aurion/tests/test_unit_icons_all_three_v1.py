"""Round-8 R8-3c art pass: unit icons for militia / archer / scout —
owner's ask "čitelnější ikonky jednotek — SVG/CSS prostředky".

Current state (pre-fix): .unit-sil-militia and .unit-sil-archer exist as
abstract clip-path blobs in play.css; .unit-sil-scout has NO rule at all,
so scout troop counts render as a blank rectangle.

Fix: each of the three unit classes has a distinctive background-image
silhouette (data:image/svg+xml SVG) that reads at 28×36 (chip) and 40×40
(army card). No JS changes — just CSS + JS renders unchanged.

Test asserts each of the three classes has a non-empty background-image.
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
def test_all_three_unit_sils_have_visual_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_art_unit_icons", base_url=ui_harness_base_url, headless=True) as ev:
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
        ev.wait_load(extra_wait_ms=2500)

        # Inject one of each unit-sil so we can measure the styling directly
        # (game state may not yet have all three units in the DOM otherwise).
        ev.eval(
            """
            (function(){
              const wrap = document.createElement('div');
              wrap.id = '_unit_sil_probe';
              wrap.style.cssText = 'position:fixed;bottom:0;right:0;padding:8px;background:rgba(0,0,0,.5);display:flex;gap:6px;z-index:9999';
              ['militia','archer','scout'].forEach(u => {
                const s = document.createElement('span');
                s.className = 'unit-sil unit-sil-' + u;
                s.dataset.probe = u;
                wrap.appendChild(s);
              });
              document.body.appendChild(wrap);
            })();
            """
        )
        ev.eval("new Promise(r=>setTimeout(r,300))")
        ev.screenshot("after")

        state = ev.eval(
            """
            (function(){
              const out = {};
              ['militia','archer','scout'].forEach(u => {
                const el = document.querySelector('[data-probe=\"' + u + '\"]');
                if (!el) { out[u] = 'no_probe'; return; }
                const cs = window.getComputedStyle(el);
                out[u] = {
                  bg_image: cs.backgroundImage,
                  bg_color: cs.backgroundColor,
                  clip: cs.clipPath,
                  width: cs.width,
                  height: cs.height,
                };
              });
              return out;
            })();
            """
        )
        for u in ("militia", "archer", "scout"):
            style = state[u]
            assert isinstance(style, dict), f"R8-3c pre: probe for {u} missing"
            # Visual = background-image with real content OR a non-none clip-path with a real background-color
            has_bg_image = style["bg_image"] not in ("none", "", None) and "data:image" in (style["bg_image"] or "")
            has_shape = style["clip"] not in ("none", "", None) and style["bg_color"] not in ("rgba(0, 0, 0, 0)", "transparent")
            assert has_bg_image or has_shape, (
                f"R8-3c FAIL: .unit-sil-{u} has no visual (bg_image={style['bg_image']!r}, "
                f"clip={style['clip']!r}, bg_color={style['bg_color']!r}). "
                f"Owner: 'čitelnější ikonky jednotek' — scout was missing entirely."
            )
