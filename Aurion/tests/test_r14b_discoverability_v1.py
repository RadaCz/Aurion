"""Round-14 BLOK B — discoverability surfacing for the 20min arc middle
third (owner rule: POVRCHUJ existující, nestav nové).

Sources per goal:
  * `../brain/wiki/known-issues.md` + `../brain/raw/601_VISION_LEDGER.md`
    catalog the "~15 backend systems without UI" and "cheapest wins".
  * R13-D real-arc playtester findings F1 (empty Army) + F5 (no
    dungeon path) are the two the middle-third arc bounces on.

Two surfaces this test proves:
  1. **F1 Army empty-state CTA**: fresh guest opens Army tab → the
     `army-soft-lock-cta` renders visibly and clicking it lands the
     player on Village (where they can build a barracks and unlock
     training). The CTA already existed in `army.js:458`; this test
     locks it in as always-reachable for a fresh guest so the tab
     never "reads as dead" again.
  2. **F5 dungeon-hub always reachable**: `renderDungeonKeyHud`
     used to gate the badge behind `shouldShowKingdomMeta()`,
     invisible until late in the arc. Now: always visible once
     `statusHasVillage()`. Clicking opens the existing
     `openDungeonHubModal` (data-testid `dungeon-hub-modal`) —
     no new UI, just surfacing what the backend already ships.
"""

from __future__ import annotations

import pytest


def _boot_fresh_play(ev, base_url):
    boot = ev.api_post_json("/api/game/beta/start", {})
    pid, tok = boot["player_id"], boot["session_token"]
    ev.set_viewport("desktop_hd")
    ev.goto("/play.html")
    ev.eval(
        f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
        f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
    )
    ev.goto("/play.html")
    ev.wait_load(extra_wait_ms=3000)
    return pid, tok


@pytest.mark.xdist_group(name="heavy_io")
def test_r14b_army_empty_state_cta_reachable_v1(ui_harness_base_url) -> None:
    """F1: fresh guest → Army tab → visible CTA that navigates to Village."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r14b_army_empty_cta", base_url=ui_harness_base_url, headless=True) as ev:
        _boot_fresh_play(ev, ui_harness_base_url)

        # Click Army tab
        clicked = ev.eval(
            "(function(){"
            "const b=document.querySelector('#tabs .tab[data-tab=\"army\"]');"
            "if(!b) return false; b.click(); return true;})()"
        )
        assert clicked, "R14-B F1 SETUP: army tab button missing"
        ev.eval("new Promise(r=>setTimeout(r,900))")

        # Fresh guest has barracks=0 and no barracks/train goal, so
        # armyShouldBeSoftLocked() is true → soft-lock panel renders.
        # The lock panel's CTA must be visible and wired to Village.
        info = ev.eval(
            """
            (function(){
              const cta = document.querySelector('[data-testid="army-soft-lock-cta"]');
              if(!cta) return {missing: true};
              const r = cta.getBoundingClientRect();
              return {
                present: true,
                visible: r.width > 0 && r.height > 0 && cta.offsetParent !== null,
                text: (cta.textContent||'').trim().slice(0, 80),
                onclickInline: !!cta.getAttribute('onclick'),
              };
            })();
            """
        )
        assert not info.get("missing"), (
            "R14-B F1 FAIL: army-soft-lock-cta not in DOM on fresh guest Army tab. "
            "The empty-state CTA is the ONE primary CTA that keeps the middle-third "
            "arc from bouncing (playtester F1 finding)."
        )
        assert info.get("visible"), f"R14-B F1 FAIL: CTA present but not visible. info={info!r}"
        assert info.get("text"), f"R14-B F1 FAIL: CTA has no label. info={info!r}"
        ev.screenshot("army_empty_cta")

        # Click it — must land on Village tab
        ev.eval("document.querySelector('[data-testid=\"army-soft-lock-cta\"]').click()")
        ev.eval("new Promise(r=>setTimeout(r,600))")
        on_village = ev.eval(
            "!!document.querySelector('#tabs .tab[data-tab=\"village\"].active') "
            "|| !!document.querySelector('[data-testid=\"village-scene\"]') "
            "|| (window.S && window.S.tab === 'village')"
        )
        assert on_village, "R14-B F1 FAIL: clicking army-soft-lock-cta didn't switch to Village tab"
        ev.screenshot("landed_on_village")


@pytest.mark.xdist_group(name="heavy_io")
def test_r14b_dungeon_hub_badge_always_reachable_v1(ui_harness_base_url) -> None:
    """F5: fresh guest sees dungeon-key-hud badge and can open dungeon-hub-modal."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r14b_dungeon_hub_reachable", base_url=ui_harness_base_url, headless=True) as ev:
        _boot_fresh_play(ev, ui_harness_base_url)

        # Force a refresh to run renderDungeonKeyHud + wireDungeonHubUi
        ev.eval("if(typeof window.refresh==='function') window.refresh(true);")
        ev.eval("new Promise(r=>setTimeout(r,1200))")

        # STEP 1: badge is present + visible for a fresh guest.
        info = ev.eval(
            """
            (function(){
              const b = document.querySelector('[data-testid="dungeon-key-hud"]');
              if(!b) return {missing: true};
              const r = b.getBoundingClientRect();
              return {
                present: true,
                visible: r.width > 0 && r.height > 0 && b.offsetParent !== null,
                text: (b.textContent||'').trim().slice(0, 40),
                display: b.style.display || '',
              };
            })();
            """
        )
        assert not info.get("missing"), (
            "R14-B F5 FAIL: dungeon-key-hud badge not in DOM on fresh guest. "
            "renderDungeonKeyHud must run and inject the badge into #topRow."
        )
        assert info.get("visible"), (
            f"R14-B F5 FAIL: badge present but hidden — the shouldShowKingdomMeta gate "
            f"was supposed to be removed. info={info!r}"
        )
        ev.screenshot("dungeon_badge_visible")

        # STEP 2: clicking opens the dungeon-hub-modal
        ev.eval("document.querySelector('[data-testid=\"dungeon-key-hud\"]').click()")
        modal_open = False
        for _ in range(15):
            ev.eval("new Promise(r=>setTimeout(r,200))")
            if ev.eval("!!document.querySelector('[data-testid=\"dungeon-hub-modal\"]')"):
                modal_open = True
                break
        assert modal_open, (
            "R14-B F5 FAIL: clicking dungeon-key-hud didn't open dungeon-hub-modal within 3s. "
            "The badge's onclick should call openDungeonHubModal()."
        )
        ev.screenshot("dungeon_hub_open")
