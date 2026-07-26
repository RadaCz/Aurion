"""B6 (playtest 2026-07-26): the onboarding tour must SKIP a step whose target is currently
hidden/locked (e.g. Kingdom behind "More") instead of falling back to highlighting the whole
#primaryScene.

The old fallback spotlighted the ENTIRE map scene via `.onboard-play-highlight` (play.css:
z-index:8602!important; pointer-events:auto), which — once B5 surfaced the guided taskmaster CTA in
the map scene — painted over and pointer-intercepted that CTA at the village->map handoff, deadening
the rail's through-line (a fresh guest's guided gold CTA went dead + dimmed). Guard: the target
resolver never falls back to the whole scene, and renderOnboardPlay skips (hides) a step whose
target is not visible, so the tour respects progressive disclosure and never blocks the guided CTA.
"""

from __future__ import annotations

from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "aurion_web"
SRC = (WEB / "js" / "onboard_play.js").read_text(encoding="utf-8")


def _fn(src: str, name: str) -> str:
    i = src.index("function " + name)
    j = src.find("\nfunction ", i + 1)
    return src[i:(j if j != -1 else len(src))]


def test_no_whole_scene_fallback_in_target_resolver():
    fvt = _fn(SRC, "firstVisibleOnboardTarget")
    # The whole-scene fallback (RETURNING #primaryScene / document.body) must be gone from the resolver.
    # (Assert on the code expression, not the bare word, so the explanatory comment doesn't trip it.)
    assert 'querySelector("#primaryScene")' not in fvt and "document.body" not in fvt, (
        "firstVisibleOnboardTarget must NOT fall back to returning the whole scene "
        "(#primaryScene / document.body) — that spotlight intercepts the guided CTA in the map scene"
    )
    assert "return null" in fvt, (
        "firstVisibleOnboardTarget must return null when no step target is visible, so the tour skips it"
    )


def test_render_skips_step_when_no_target_visible():
    render = _fn(SRC, "renderOnboardPlay")
    hi = render.index("onboard-play-highlight")  # the first (main target) highlight
    guard = render.rfind("if(!target)", 0, hi)
    assert guard != -1, (
        "renderOnboardPlay must guard on a null target (skip the step) BEFORE adding onboard-play-highlight"
    )
    seg = render[guard:hi]
    assert "hideOnboardOverlay" in seg and "return" in seg, (
        "the null-target guard must hideOnboardOverlay + return (skip the hidden/locked step), "
        "never proceed to spotlight the scene"
    )
