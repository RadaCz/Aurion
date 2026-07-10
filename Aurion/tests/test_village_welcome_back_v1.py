"""v713 slice 1 — welcome-back summary in the village scene.

The old "since last time" panel showed the newest 3 feed rows on every
render (no notion of "last time") plus up to three gold buttons (breaking
the one-primary-CTA rule). The welcome-back contract:
  - what finished is filtered by tick > last-seen (localStorage, per player);
  - army + incoming rows come from live travels (isHostileTravel /
    travelEtaTicks) — ETA is computed from execute_tick, never invented;
  - exactly ONE gold Next action (flowPrimaryAction), not a chip row;
  - nothing new and no incoming -> the panel hides (null), no empty shell.
Static source contract; live behavior rides the browser gates.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _fn() -> str:
    js = _read("js/village.js")
    return js.split("function villageSinceLastTimeHtml", 1)[1].split(
        "\nwindow.villageSinceLastTimeHtml", 1)[0]


def test_welcome_back_filters_by_last_seen_tick():
    fn = _fn()
    assert "vslLastSeenTick" in fn, "must read the per-player last-seen tick"
    assert "localStorage" in _read("js/village.js").split(
        "function vslLastSeenTick", 1)[1].split("\nfunction ", 1)[0]
    assert re.search(r"tick\)\s*>\s*", fn), "events must be newer than last seen"


def test_welcome_back_incoming_uses_real_eta():
    fn = _fn()
    assert "isHostileTravel" in fn, "incoming row must come from real hostile travels"
    assert "travelEtaTicks" in fn, "ETA must be computed, never guessed"
    assert "vsl-incoming" in fn


def test_welcome_back_single_next_action():
    fn = _fn()
    assert "flowPrimaryAction" in fn, "Next = the flow primary action"
    assert "vsl-next" in fn
    assert fn.count("btn sm gold") <= 1, "one gold CTA per scene — no chip rows"


def test_welcome_back_hides_when_nothing_new():
    fn = _fn()
    assert "return null" in fn, "no empty panel when there is nothing to say"


def test_welcome_back_i18n_keys_in_both_locales():
    # village.sinceLastTitle is reused (finally truthful — the filter exists);
    # village.recommendedTitle retired with the chip row (v713 owner brief).
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("village.sinceLastTitle", "village.welcomeBack.incoming",
                "village.welcomeBack.armyAway", "village.welcomeBack.next",
                "village.welcomeBack.dismiss"):
        assert f'"{key}"' in en, f"{key} missing in en.js (SSOT)"
        assert f'"{key}"' in cs, f"{key} missing in cs.js (mirror)"
    for cat in ("i18n/en.js", "i18n/cs.js", "en.js", "cs.js"):
        assert "village.recommendedTitle" not in _read(cat), \
            f"retired chip-row key must stay deleted ({cat})"
