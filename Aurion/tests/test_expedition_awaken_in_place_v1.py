"""The expedition hall must awaken the commander in place, not strand the player.

Found live (fresh guest, barracks 0): the Expedition hall's "Awaken
commander" CTA called promptAwakenHeroForExpedition(), which toasts and
switchTab("army") — but with no barracks the Army tab renders its locked
panel ("Build Barracks first"), which contains no awaken button. The
funnel's own CTA led to a dead end, and the owner read it as
"expeditions cannot be started". The engine's HERO_CREATE handler
(tick_runner) has no building requirement, so the detour was never
necessary — the hall can awaken directly.

Second silent failure in the same flow: openActiveExpeditionModal()
returned silently when the detail fetch failed or carried no scene, so
"Start expedition" could appear to do nothing with zero feedback. A
running expedition with an unloadable scene must say so.

Static-source contract + i18n keys, matching the codebase convention.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _fn_body(src: str, header: str) -> str:
    i = src.index(header)
    start = src.index("{", i)
    depth = 0
    for j in range(start, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[start : j + 1]
    raise AssertionError(f"unbalanced braces after {header!r}")


def test_awaken_prompt_awakens_in_place():
    body = _fn_body(_read("js/expedition.js"), "function promptAwakenHeroForExpedition(")
    assert "doRecruitHero" in body, (
        "the hall's awaken CTA must issue the HERO_CREATE flow directly "
        "(doRecruitHero) — the engine has no building requirement for it"
    )


def test_awaken_prompt_does_not_detour_to_army_tab_as_primary():
    body = _fn_body(_read("js/expedition.js"), "function promptAwakenHeroForExpedition(")
    # A fallback branch may keep switchTab for the no-function edge, but the
    # PRIMARY path must not be an unconditional tab detour: the direct awaken
    # call has to appear before any switchTab mention.
    awaken_at = body.find("doRecruitHero")
    detour_at = body.find('switchTab("army")')
    assert awaken_at != -1 and (detour_at == -1 or awaken_at < detour_at), (
        'switchTab("army") strands a barracks-less player on the locked army '
        "panel, which has no awaken button"
    )


def test_scene_load_failure_is_not_silent():
    body = _fn_body(_read("js/expedition.js"), "async function openActiveExpeditionModal(")
    assert "expedition.sceneLoadErr" in body, (
        "a running expedition whose scene cannot be loaded must tell the "
        "player (expedition.sceneLoadErr), not return silently"
    )


def test_awaken_copy_no_longer_points_to_army_tab():
    for rel in ("i18n/en.js", "i18n/cs.js"):
        src = _read(rel)
        line = next(l for l in src.splitlines() if '"expedition.awakenFirst"' in l)
        assert "Army tab" not in line and "Armáda" not in line and "Armád" not in line, (
            f"{rel}: awakenFirst still directs players to the Army tab, "
            "but awakening now happens in place"
        )


def test_scene_load_err_keys_exist_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for src, name in ((en, "en.js"), (cs, "cs.js")):
        assert '"expedition.sceneLoadErr"' in src, f"{name} missing expedition.sceneLoadErr"
