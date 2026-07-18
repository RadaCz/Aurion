"""CONTRACT std. (readable surface) — the resource HUD is never clipped off the viewport.

Playtest of articles 1-5 (2026-07-18), finding F5 (confusing, hits every article):
measured `resbar` bounding rect at 1280x800 -> top = **-38 px**, height 128 (wrapped
to two rows), with the Food card dropping to y=37 and floating over the village-info
row. At 1920x1080 top = -8 px (still clipped). Concrete consequence: the Reports
heading rendered as "**rts**" because the floating Food card covered "Repo".

Cause (CSS specificity gap):
  play.css:29                 .resbar{ ... flex-wrap:wrap ... }
  aurion-shell.css:93-100     body.game-play .aurion-hud .resbar{ flex; overflow-x:auto; ... }
The shell rule overrides display/gap/flex/overflow but never sets `flex-wrap`, so
`wrap` from play.css survives. The `flex-wrap:nowrap!important` fix existed ONLY
inside `@media (max-width:720px)` (play-travian-ui.css:756), i.e. mobile only. On
desktop the bar wrapped to two rows; `.aurion-hud` is position:fixed with a fixed
`--hud-h` and `align-items:center`, so the over-tall child got centred and spilled
ABOVE the viewport. Intended design is nowrap + horizontal scroll (overflow-x:auto).

Pin: on desktop widths the HUD resource bar stays inside the viewport and on one row.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="ui_harness")
@pytest.mark.parametrize("preset", ["desktop", "desktop_hd"])
def test_hud_resbar_stays_inside_viewport_v1(ui_harness_base_url, preset) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice=f"f5_hud_{preset}", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        ev.set_viewport(preset)
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3500)
        for _ in range(15):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('.aurion-hud .resbar')"):
                break

        rect = ev.eval(
            "(function(){const b=document.querySelector('.aurion-hud .resbar');"
            "if(!b) return null; const r=b.getBoundingClientRect();"
            "return {top:Math.round(r.top), height:Math.round(r.height), bottom:Math.round(r.bottom)};})()"
        )
        assert rect, "no .aurion-hud .resbar in DOM"
        ev.screenshot(f"hud_{preset}")

        assert rect["top"] >= 0, (
            f"CONTRACT FAIL ({preset}): the resource HUD is clipped off the top of the viewport "
            f"(top={rect['top']}px) — values are cut and the overflowing card floats over the "
            f"content below (playtest F5: Reports heading rendered as 'rts'). rect={rect}"
        )
        # One row: a wrapped bar is what pushes it out of the fixed-height HUD.
        assert rect["height"] <= 72, (
            f"CONTRACT FAIL ({preset}): the resource bar wrapped to multiple rows "
            f"(height={rect['height']}px) inside a fixed-height HUD — it will overflow. "
            f"Intended design is one row with horizontal scroll (overflow-x:auto). rect={rect}"
        )
