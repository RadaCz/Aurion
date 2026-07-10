"""Village readability (v710d): no double level label, human worker-share copy.

Two of the audit's readability hits are verifiable in code:
  - built center buildings rendered the level TWICE — the corner lvtag ("L1")
    AND the name plate ("HQ Lv1"). One level display: the lvtag keeps it, the
    name plate is just the name.
  - "25% on Food" (villager.fieldShare) explained nothing; the value is the
    villager work allocation — say so.
Static contracts; the overlap/contrast items are CSS and verified live.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_single_level_display_on_center_buildings():
    village = _read("js/village.js")
    flat = village.replace(" ", "")
    # the always-on NAME PLATE shows the name only (the corner lvtag carries
    # the level); the on-demand parcel TIP may still spell it out
    assert '"nm">${escHtml(slotName)}${lv>0' not in flat, \
        "name plate must not repeat the level — the lvtag carries it"
    assert 'L${lv}' in village, "the corner lvtag stays the ONE always-on level display"


def test_worker_share_copy_is_human():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    m = re.search(r'"villager\.fieldShare"\s*:\s*"([^"]*)"', en)
    assert m and "villagers" in m.group(1), \
        f"'{m.group(1) if m else None}' — say WHO the percent is (villager allocation)"
    mc = re.search(r'"villager\.fieldShare"\s*:\s*"([^"]*)"', cs)
    assert mc and ("vesničan" in mc.group(1) or "vesnican" in mc.group(1))
