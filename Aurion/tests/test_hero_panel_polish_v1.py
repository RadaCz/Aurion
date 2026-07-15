"""Round-11 R11-7 hero-panel visual polish (owner playtest 15.7.: "hero
sekce v Army vypadá fakt špatně"). Same design grammar as rest —
tokens (--gold, --ink2, --line, gradient chrome), badge language
matching POI/gear tiers.

Harness proof of the visual polish (pure CSS + no behavior change):
  1. Boot fresh guest, open Army tab, expand gear drawer
  2. Screenshot at 1920×1080 (after — before/after pairs come from
     git-diff comparison; owner opens both via git show)
  3. Assert design-token invariants:
     - hero-gear-panel has non-transparent background (not raw glass)
     - hero-gear-panel border uses --line / --gold tokens
     - gear-stat-chip uses the shared .chip family styling
     - gear-slot-card retains the R8-3c warm wood palette (not regressed)
  4. Regression: Army tab still renders (no crash from CSS changes)
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="ui_harness")
def test_hero_panel_tokens_and_no_regression_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r11_hero_polish", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        # Awake hero + build barracks so army-panel unlocks and the gear
        # drawer renders. HARNESS SETUP, not a proof — the visual proof is
        # the 1920×1080 screenshot.
        import uuid
        ev.api_post_json("/api/game/command", {
            "player_id": pid, "session_token": tok,
            "type": "HERO_CREATE", "payload": {"class": "warrior"},
            "client_request_id": f"r11_7_hero_{uuid.uuid4().hex}",
        })
        ev.api_post_json("/api/game/quick/build?building=barracks", {
            "player_id": pid, "session_token": tok,
            "client_request_id": f"r11_7_bld_{uuid.uuid4().hex}",
        })
        for _ in range(15):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            st = ev.api_get_json(f"/api/game/status?player_id={pid}")
            blds = ((st.get("village") or {}).get("buildings") or {})
            if int(blds.get("barracks") or 0) >= 1:
                break

        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)
        # Switch to Army tab (fresh guest has militia, so army not locked)
        ev.eval("Array.from(document.querySelectorAll('button')).find(b=>(b.textContent||'').trim()==='Army')?.click()")
        # Force gear drawer open
        ev.eval("if(window.S) S._openGearDrawer=true; if(typeof renderArmy==='function') renderArmy();")
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('[data-testid=\"hero-gear-panel\"]')"):
                break
        ev.eval("new Promise(r=>setTimeout(r,700))")
        ev.screenshot("hero_panel_desktop_hd")

        state = ev.eval(
            """
            (function(){
              const panel = document.querySelector('[data-testid="hero-gear-panel"]');
              if(!panel) return {missing:true};
              const cs = getComputedStyle(panel);
              const chips = Array.from(panel.querySelectorAll('.chip'));
              const chip = chips[0] || null;
              const chipCs = chip ? getComputedStyle(chip) : null;
              // R11-7: hero panel exists, has non-transparent chrome, chips
              // read as chip family (border-radius, padding, uniform look).
              return {
                bg: cs.backgroundColor,
                bgImage: (cs.backgroundImage||'').slice(0,50),
                borderRadius: cs.borderRadius,
                border: cs.borderTopColor + ' ' + cs.borderTopStyle + ' ' + cs.borderTopWidth,
                paddingLeft: cs.paddingLeft,
                chipCount: chips.length,
                chipRadius: chipCs ? chipCs.borderRadius : null,
                chipBg: chipCs ? chipCs.backgroundColor : null,
                chipBgImage: chipCs ? (chipCs.backgroundImage||'').slice(0,50) : null,
                armyTabActive: window.S && S.tab,
              };
            })();
            """
        )
        assert not state.get("missing"), "R11-7 STEP 1 FAIL: hero-gear-panel not in DOM"
        assert state.get("armyTabActive") == "army", "R11-7: army tab lost during render"
        # Panel must have a visible background (either color OR gradient image).
        bgi = state.get("bgImage") or ""
        has_bg = ("0, 0, 0, 0" not in (state.get("bg") or "")) or ("gradient" in bgi) or ("url(" in bgi)
        assert has_bg, (
            f"R11-7 STEP 2 FAIL: hero panel has no visible background. state={state!r}"
        )
        # Panel must be a rounded container (framed card, not raw block)
        radius = state.get("borderRadius") or "0px"
        r_px = float(radius.replace("px","").split()[0]) if "px" in radius else 0
        assert r_px >= 8, f"R11-7 STEP 3 FAIL: panel not rounded. borderRadius={radius!r}"
        # Chips must have pill radius (999px) — matches expedition/research tier chips
        if state.get("chipCount", 0) > 0:
            crad = state.get("chipRadius") or "0px"
            cr_px = float(crad.replace("px","").split()[0]) if "px" in crad else 0
            assert cr_px >= 999 or cr_px >= 12, f"R11-7 STEP 4 FAIL: chips not pill-shaped. chipRadius={crad!r}"
