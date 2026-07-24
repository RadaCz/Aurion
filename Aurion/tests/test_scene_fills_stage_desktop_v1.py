"""UI-diet slice D: the scene must actually FILL the stage on desktop — RENDERED, not string-matched.

The static play.css guard (grid-template-columns:1fr present) passed while the live desktop scene
was squeezed to ~132px: a leftover `@media(min-width:1025px){ .game-shell .primary-scene{grid-column:2} }`
placed the scene in an implicit second column, leaving the 1fr track empty. Named mistake #13 — a green
string test that never measured the rendered layout. This guard measures the real box at >=1280px.
"""

from __future__ import annotations

import pytest


def _boot_play(ev, pid, tok):
    ev.set_viewport((1440, 900))  # desktop, >=1280 (the @media band where the bug lived)
    ev.goto("/play.html")
    ev.eval(
        f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
        f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done'); localStorage.setItem('aurion.locale','en');"
    )
    ev.goto("/play.html")
    ev.wait_load(extra_wait_ms=3500)


@pytest.mark.xdist_group(name="ui_harness")
def test_scene_fills_stage_at_desktop_width_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_scene_fills_stage", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        _boot_play(ev, pid, tok)

        # Force the INTENDED shell layout deterministically: .game-shell's base rule is display:grid,
        # but a transient JS/state override can flip it to block (map-scene mode) and heal the bug by
        # accident. We test the grid layout the flatten targeted — that is what a fresh player sees on
        # the village tab before visiting the map.
        m = ev.eval(
            "(() => {"
            "  const shell = document.querySelector('.game-shell');"
            "  const scene = document.querySelector('#primaryScene');"
            "  if (!shell || !scene) return {err:'missing', shell:!!shell, scene:!!scene};"
            "  shell.style.display='grid';"
            "  shell.classList.remove('map-rails-collapsed');"
            "  const sw = shell.getBoundingClientRect().width;"
            "  const pw = scene.getBoundingClientRect().width;"
            "  return {shellW: Math.round(sw), sceneW: Math.round(pw), ratio: sw>0 ? pw/sw : 0,"
            "          cols: getComputedStyle(shell).gridTemplateColumns,"
            "          sceneGridColumn: getComputedStyle(scene).gridColumn};"
            "})()"
        )
        assert not m.get("err"), f"shell/scene not rendered: {m}"
        # In the grid layout the scene must occupy the great majority of the shell — it IS the stage now.
        assert m["ratio"] >= 0.80, (
            f"scene does not fill the stage at 1440px in the grid layout: sceneW={m['sceneW']} of "
            f"shellW={m['shellW']} (ratio {m['ratio']:.2f}); grid cols={m['cols']!r}, "
            f"scene grid-column={m['sceneGridColumn']!r}"
        )
        # and it must NOT be pinned into a second (implicit) column on the single 1fr track.
        assert m["sceneGridColumn"] not in ("2", "2 / 3", "2 / auto"), (
            f"scene is pinned to grid-column {m['sceneGridColumn']!r} on a 1-track grid — the empty 1fr "
            f"track squeezes it (this is the slice-D regression)."
        )
