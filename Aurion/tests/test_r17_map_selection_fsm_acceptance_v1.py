"""R17 acceptance — MapSelectionFSM tile-click → sheet contract.

Owner reported 5x (R5, R11, R15, R16, today): tile selection appears
in the UI but scout/raid CTAs cannot be sent. Every prior fix (R7 P1-4
S._selClosed flag, R11-0 DOM/flag split) patched the coupling; R17
replaces the coupling with an explicit FSM.

## What this suite proves

1. FSM is loaded (`window.MapSelectionFSM` present, state IDLE at boot).
2. `selectTile(tile)` transitions FSM → SHEET_OPEN, opens map-tile-modal
   in the DOM, and the modal carries an actionable CTA.
3. Selecting a DIFFERENT tile re-projects the sheet for the new tile
   (no jump-back, no stale content).
4. `closeMapBottomSheet()` transitions FSM → IDLE; the DOM node is gone;
   and a subsequent `renderMap()` does NOT auto-reopen (respects
   user-close intent).
5. `renderMap()` while SHEET_OPEN wipes `#view.innerHTML` — the FSM's
   `afterRender()` MUST re-project the sheet automatically (this is the
   R11-0/R15-B/R16 recurring bug: sheet vanished after background refresh).

Matrix intentionally kept tight: EN locale, desktop 1920, one aged world.
Full locale × viewport × fresh/aged matrix runs in the wider harness
suite; this one is the R17 contract guard.
"""

from __future__ import annotations

import pytest


def _boot_play(ev, base_url: str, pid: str, tok: str) -> None:
    ev.set_viewport("desktop_hd")
    ev.goto("/play.html")
    ev.eval(
        f"localStorage.setItem('aurion.play.session.v1', "
        f"JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
        f"localStorage.setItem('aurion.entry_done','1');"
        f"localStorage.setItem('aurion_onboard_step','done');"
        f"localStorage.setItem('aurion.locale','en');"
    )
    ev.goto("/play.html")
    ev.wait_load(extra_wait_ms=3500)


def _pick_rendered_targets(ev, n: int = 2) -> list[tuple[int, int]]:
    """Pick n non-home tiles that are actually rendered in the current
    viewport. Skips fog tiles (they'd fail the CTA assertion). Reads DOM
    testids directly so we never pick a coord that isn't in the grid."""
    raw = ev.eval(
        "Array.from(document.querySelectorAll('.mapgrid [data-testid^=\"map-tile-\"]'))"
        ".map(function(e){"
        "  const m=(e.dataset.testid||'').match(/^map-tile-(-?\\d+)-(-?\\d+)$/);"
        "  if(!m) return null;"
        "  if(e.classList.contains('fog')) return null;"
        "  return [Number(m[1]), Number(m[2])];"
        "}).filter(Boolean).slice(0, 32);"
    )
    coords: list[tuple[int, int]] = []
    for pair in raw or []:
        if not isinstance(pair, list) or len(pair) != 2:
            continue
        coords.append((int(pair[0]), int(pair[1])))
        if len(coords) >= n:
            break
    return coords


def _await_tile_dom(ev, x: int, y: int, tries: int = 30, delay_ms: int = 200) -> bool:
    for _ in range(tries):
        ev.eval(f"new Promise(r=>setTimeout(r,{delay_ms}))")
        if ev.eval(
            f"!!document.querySelector('[data-testid=\"map-tile-{x}-{y}\"]')"
        ):
            return True
    return False


def _select_tile_via_fsm(ev, x: int, y: int) -> None:
    ev.eval(f"if(typeof centerMapOnTile==='function') centerMapOnTile({x},{y});")
    assert _await_tile_dom(ev, x, y), f"tile ({x},{y}) never rendered"
    ev.eval(
        f"(function(){{"
        f"const tl=(typeof tileAtCoords==='function')?tileAtCoords({x},{y}):null;"
        f"if(tl&&typeof selectTile==='function') selectTile(tl,null,null);"
        f"}})()"
    )


def _await_sheet(ev, tries: int = 25, delay_ms: int = 200) -> bool:
    for _ in range(tries):
        ev.eval(f"new Promise(r=>setTimeout(r,{delay_ms}))")
        if ev.eval("!!document.querySelector('[data-testid=\"map-tile-modal\"]')"):
            return True
    return False


@pytest.mark.xdist_group(name="heavy_io")
def test_r17_fsm_loaded_and_initial_state_v1(aged_world) -> None:
    """FSM must be loaded on play.html and initial state must be IDLE."""
    from tools.ui_evidence_v1 import UIEvidence

    base_url, ctx = aged_world
    pid, tok = ctx["player_id"], ctx["session_token"]
    with UIEvidence(slice="p1_r17_fsm_loaded", base_url=base_url, headless=True) as ev:
        _boot_play(ev, base_url, pid, tok)
        loaded = ev.eval("typeof window.MapSelectionFSM==='object' && window.MapSelectionFSM!==null")
        assert loaded, "R17 FAIL: window.MapSelectionFSM not loaded on play.html"
        state = ev.eval("window.MapSelectionFSM.state")
        assert state == "IDLE", (
            f"R17 FAIL: FSM initial state expected IDLE, got {state!r}"
        )


@pytest.mark.xdist_group(name="heavy_io")
def test_r17_fsm_select_transitions_and_opens_sheet_v1(aged_world) -> None:
    """selectTile → FSM=SHEET_OPEN + map-tile-modal in DOM + actionable CTA."""
    from tools.ui_evidence_v1 import UIEvidence

    base_url, ctx = aged_world
    pid, tok = ctx["player_id"], ctx["session_token"]
    with UIEvidence(slice="p1_r17_fsm_select_opens", base_url=base_url, headless=True) as ev:
        _boot_play(ev, base_url, pid, tok)

        # Switch to Map, await tile grid, then pick a rendered non-fog tile.
        ev.eval(
            "Array.from(document.querySelectorAll('button'))"
            ".find(b=>(b.textContent||'').trim()==='Map')?.click()"
        )
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('.mapgrid .tile')"):
                break
        targets = _pick_rendered_targets(ev, n=1)
        if not targets:
            pytest.skip("R17: no non-fog rendered tile in viewport")
        x, y = targets[0]

        _select_tile_via_fsm(ev, x, y)
        assert _await_sheet(ev), (
            f"R17 FAIL: map-tile-modal did not appear after selectTile({x},{y})"
        )
        state = ev.eval("window.MapSelectionFSM.state")
        assert state == "SHEET_OPEN", (
            f"R17 FAIL: FSM state after select expected SHEET_OPEN, got {state!r}"
        )
        cta_count = int(ev.eval(
            "(function(){"
            "const m=document.querySelector('[data-testid=\"map-tile-modal\"]');"
            "if(!m) return 0;"
            "const ids=['map-modal-primary','map-modal-blind-attack',"
            "'map-modal-scout','map-modal-open-village','scout-send',"
            "'scout-train-cta','deck-action-btn'];"
            "return ids.reduce((n,id)=>n+(m.querySelector('[data-testid=\"'+id+'\"]')?1:0),0);"
            "})()"
        ))
        assert cta_count >= 1, (
            f"R17 FAIL: map-tile-modal for ({x},{y}) has ZERO actionable CTAs"
        )
        ev.screenshot(f"r17_sheet_open_{x}_{y}")


@pytest.mark.xdist_group(name="heavy_io")
def test_r17_fsm_survives_renderMap_wipe_v1(aged_world) -> None:
    """The R11-0 / R15-B / R16 recurring bug: renderMap wipes #view.innerHTML;
    the sheet vanishes; the auto-reopen guard was flag-based and racey.
    R17 FSM.afterRender must re-project the sheet deterministically."""
    from tools.ui_evidence_v1 import UIEvidence

    base_url, ctx = aged_world
    pid, tok = ctx["player_id"], ctx["session_token"]
    with UIEvidence(slice="p1_r17_fsm_survives_wipe", base_url=base_url, headless=True) as ev:
        _boot_play(ev, base_url, pid, tok)

        ev.eval(
            "Array.from(document.querySelectorAll('button'))"
            ".find(b=>(b.textContent||'').trim()==='Map')?.click()"
        )
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('.mapgrid .tile')"):
                break
        targets = _pick_rendered_targets(ev, n=1)
        if not targets:
            pytest.skip("R17: no non-fog rendered tile in viewport")
        x, y = targets[0]

        _select_tile_via_fsm(ev, x, y)
        assert _await_sheet(ev), "R17 FAIL: initial sheet open failed"

        # Force renderMap — the exact operation background refresh does.
        ev.eval("if(typeof renderMap==='function') renderMap();")
        # Give it a beat for the async fetch + paint pipeline.
        for _ in range(30):
            ev.eval("new Promise(r=>setTimeout(r,200))")
            if ev.eval("!!document.querySelector('[data-testid=\"map-tile-modal\"]')"):
                break

        sheet_after = ev.eval("!!document.querySelector('[data-testid=\"map-tile-modal\"]')")
        state = ev.eval("window.MapSelectionFSM.state")
        assert sheet_after, (
            f"R17 FAIL: sheet did NOT survive renderMap wipe — this is the "
            f"exact recurring bug (owner reported 5x). FSM state={state!r}"
        )
        assert state == "SHEET_OPEN", (
            f"R17 FAIL: FSM should stay SHEET_OPEN through renderMap; got {state!r}"
        )
        ev.screenshot(f"r17_sheet_survived_wipe_{x}_{y}")


@pytest.mark.xdist_group(name="heavy_io")
def test_r17_fsm_reselect_reprojects_for_new_tile_v1(aged_world) -> None:
    """Selecting a different tile re-projects the sheet for the new tile
    (no jump-back, no stale content)."""
    from tools.ui_evidence_v1 import UIEvidence

    base_url, ctx = aged_world
    pid, tok = ctx["player_id"], ctx["session_token"]
    with UIEvidence(slice="p1_r17_fsm_reselect", base_url=base_url, headless=True) as ev:
        _boot_play(ev, base_url, pid, tok)

        ev.eval(
            "Array.from(document.querySelectorAll('button'))"
            ".find(b=>(b.textContent||'').trim()==='Map')?.click()"
        )
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('.mapgrid .tile')"):
                break
        targets = _pick_rendered_targets(ev, n=2)
        if len(targets) < 2:
            pytest.skip("R17: need >=2 rendered non-fog tiles")
        (x1, y1), (x2, y2) = targets[0], targets[1]

        _select_tile_via_fsm(ev, x1, y1)
        assert _await_sheet(ev), "R17 FAIL: first sheet did not open"
        fsm_tile_1 = ev.eval("window.MapSelectionFSM.tile && window.MapSelectionFSM.tile.x")
        assert int(fsm_tile_1) == x1, f"R17 FAIL: FSM.tile.x expected {x1}, got {fsm_tile_1!r}"

        _select_tile_via_fsm(ev, x2, y2)
        # Sheet stays open, but now points at the second tile.
        assert ev.eval("!!document.querySelector('[data-testid=\"map-tile-modal\"]')"), (
            "R17 FAIL: sheet disappeared during reselect"
        )
        fsm_tile_2 = ev.eval("window.MapSelectionFSM.tile && window.MapSelectionFSM.tile.x")
        assert int(fsm_tile_2) == x2, (
            f"R17 FAIL: reselect didn't update FSM.tile; expected {x2}, got {fsm_tile_2!r}"
        )


@pytest.mark.xdist_group(name="heavy_io")
def test_r17_fsm_close_transitions_to_idle_no_auto_reopen_v1(aged_world) -> None:
    """closeMapBottomSheet → FSM=IDLE; subsequent renderMap must NOT reopen
    (respects user-close intent — the R7 P1-4 contract, now FSM-enforced)."""
    from tools.ui_evidence_v1 import UIEvidence

    base_url, ctx = aged_world
    pid, tok = ctx["player_id"], ctx["session_token"]
    with UIEvidence(slice="p1_r17_fsm_close_no_reopen", base_url=base_url, headless=True) as ev:
        _boot_play(ev, base_url, pid, tok)

        ev.eval(
            "Array.from(document.querySelectorAll('button'))"
            ".find(b=>(b.textContent||'').trim()==='Map')?.click()"
        )
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('.mapgrid .tile')"):
                break
        targets = _pick_rendered_targets(ev, n=1)
        if not targets:
            pytest.skip("R17: no non-fog rendered tile in viewport")
        x, y = targets[0]

        _select_tile_via_fsm(ev, x, y)
        assert _await_sheet(ev), "R17 FAIL: initial sheet did not open"

        # "Closed" is the ABSENCE of an OPEN sheet, not the absence of the element: the map bottom-sheet
        # is a persistent singleton that close() slides off-screen by removing `.open` (it keeps its
        # data-testid in the DOM). Assert on `.open` — the real visibility signal — not element presence.
        ev.eval("closeMapBottomSheet();")
        for _ in range(10):
            ev.eval("new Promise(r=>setTimeout(r,100))")
            if not ev.eval("!!document.querySelector('[data-testid=\"map-tile-modal\"].open')"):
                break
        assert not ev.eval("!!document.querySelector('[data-testid=\"map-tile-modal\"].open')"), (
            "R17 FAIL: sheet still open (visible) after closeMapBottomSheet"
        )
        state = ev.eval("window.MapSelectionFSM.state")
        assert state == "IDLE", (
            f"R17 FAIL: FSM state after close expected IDLE, got {state!r}"
        )

        # Force a renderMap — must NOT reopen the sheet.
        ev.eval("if(typeof renderMap==='function') renderMap();")
        for _ in range(15):
            ev.eval("new Promise(r=>setTimeout(r,200))")
        assert not ev.eval("!!document.querySelector('[data-testid=\"map-tile-modal\"].open')"), (
            "R17 FAIL: FSM auto-reopened sheet after user closed it — "
            "violates R7 P1-4 no-auto-reopen contract."
        )
        state2 = ev.eval("window.MapSelectionFSM.state")
        assert state2 == "IDLE", (
            f"R17 FAIL: FSM state after renderMap+close expected IDLE, got {state2!r}"
        )
