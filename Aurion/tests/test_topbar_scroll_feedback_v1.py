"""Topbar accounting + scene scroll + gain feedback (audit #3/#40/#45).

Three small player-truth gaps, verified in code before writing this:
  - switchTab never reset scroll — a scene could open mid-scroll with its
    primary CTA off-screen (audit #45; the Army screenshot mid-scroll).
  - the resource card showed the value + per-tick gain but NOT the storage
    cap ("453/1000") nor a near-full warning, though eff.resource_cap is
    already in status (audit #3).
  - loot/reward jumps looked no different from ordinary production — the bar
    now flashes gains ABOVE the per-tick production (delta > pp = loot-like;
    plain production never flashes), computed from state diffs only
    (audit #40).
Static contracts; the live behavior rides the existing browser gates.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_scene_switch_resets_scroll():
    app = _read("js/app.js")
    fn = app.split("function switchTab")[1]
    fn = fn[:fn.index("\nfunction ")] if "\nfunction " in fn else fn
    assert "scrollTo(0" in fn.replace(" ", ""), \
        "opening a scene must land at its top (primary CTA visible)"


def test_resource_card_shows_storage_cap():
    coach = _read("js/coach.js")
    top = coach.split("function renderTop")[1]
    assert "res-cap" in top, "the card must show the storage cap next to the value"
    assert "res-storage-warn" in top, "near-full storage needs a visible warning state"


def test_storage_warning_i18n_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("res.storageNearFull",):
        assert f'"{key}"' in en and f'"{key}"' in cs


def test_gain_flash_only_above_production():
    coach = _read("js/coach.js")
    top = coach.split("function renderTop")[1]
    assert "res-gain-flash" in top, "above-production gains must flash the card"
    # the trigger compares the observed delta against the per-tick production —
    # plain production must never flash
    assert re.search(r"delta\s*>\s*", top), "flash must be gated on delta > production"
