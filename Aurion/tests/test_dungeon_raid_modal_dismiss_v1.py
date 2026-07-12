"""P4 overlapping panels (owner directive 2026-07-12): "tile detail pod
raid modalem".

openAttackModal already dismisses any open map bottom sheet / game modal
before opening (fixed 2026-07-07, "One modal on top: dismiss any open
tile/game panel so the raid does not stack over it"). openDungeonRaidModal
-- the dungeon-tier raid variant, triggered from the same map tile detail
sheet -- never got the same treatment, so a dungeon raid stacks its modal
directly over the still-open tile detail panel.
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


def test_dungeon_raid_modal_dismisses_map_bottom_sheet():
    src = _read("js/combat.js")
    body = _fn_body(src, "async function openDungeonRaidModal(")
    assert "closeMapBottomSheet" in body, (
        "openDungeonRaidModal must dismiss the map tile-detail bottom "
        "sheet before opening, matching openAttackModal's own fix -- "
        "otherwise the dungeon raid modal stacks over the still-open "
        "tile detail panel"
    )
