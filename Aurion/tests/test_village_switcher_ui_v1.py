"""Multi-Village Phase 1, Task 3 (owner-approved 2026-07-13): village switcher
UI. Backend already returns status.villages (all owned) + status.village_id
(the active one) and accepts ?village_id= to select which one is active
(test_status_multi_village_v1.py). This is the client half: a switcher
control that lists owned villages and lets the player pick the active one.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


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


def test_store_has_active_village_id_field():
    src = _read("js/store.js")
    assert "activeVillageId" in src, "S must track which village the player has selected"


def test_switch_active_village_function_exists_and_refreshes():
    src = _read("js/app.js") + _read("js/store.js") + _read("js/village.js")
    assert "function switchActiveVillage" in src
    body = _fn_body(src, "function switchActiveVillage(")
    assert "activeVillageId" in body, "switching must set S.activeVillageId"
    assert "refresh(" in body, "switching must re-fetch status for the new active village"


def test_refresh_passes_active_village_selector_to_status_fetch():
    src = _read("js/app.js")
    body = _fn_body(src, "async function refresh(")
    assert "activeVillageId" in body
    assert "village_id" in body, "refresh must forward the selector as the village_id query param"


def test_village_switcher_render_function_exists():
    src = _read("js/village.js")
    assert "function renderVillageSwitcher" in src
    body = _fn_body(src, "function renderVillageSwitcher(")
    assert "village-switcher" in body, "missing a testid for the switcher container"
    assert "switchActiveVillage" in body, "clicking an item must call the switch function"


def test_village_switcher_only_shows_with_multiple_villages():
    src = _read("js/village.js")
    body = _fn_body(src, "function renderVillageSwitcher(")
    assert re.search(r"villages\.length\s*<\s*2", body) or re.search(r"villages\.length\s*<=\s*1", body), (
        "a single-village player must not see a switcher (nothing to switch to)"
    )


def test_village_switcher_wired_into_merged_scene():
    src = _read("js/village.js")
    assert "renderVillageSwitcher()" in src, "switcher must actually be rendered somewhere, not just defined"
