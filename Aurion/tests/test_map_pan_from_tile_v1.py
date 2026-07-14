"""Round-6 P1-3 (owner: "P1-3 pan/drag mapy"): map pan/drag exists in
map_interact.js but the pointerdown gate `if (e.target.closest('.tile') &&
!e.altKey) return` blocks drag when clicked on a tile. Since tiles cover
most of the map surface, owner reports "nejde posouvat".

Fix: on tile pointerdown, still track movement — if pointer moves > 5px
before pointerup, treat as pan (not tile click) and suppress the tile-click.
Guard test asserts the file no longer contains the unconditional tile-return
gate.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MI = ROOT / "aurion_web" / "js" / "map_interact.js"


def test_pointerdown_no_unconditional_tile_return_v1() -> None:
    src = MI.read_text(encoding="utf-8")
    # Old shape: `if(e.target.closest(".tile")&&!e.altKey) return;` at the top
    # of pointerdown — blocks pan entirely on tiles. The fix should either
    # remove this line or gate it on additional condition (e.g. only after
    # movement threshold decision).
    naked = re.search(
        r'pointerdown[^{]*\{\s*if\s*\(\s*e\.target\.closest\(\s*[\'"]\.tile[\'"]\s*\)\s*&&\s*!e\.altKey\s*\)\s*return',
        src,
    )
    assert not naked, (
        "map_interact.js pointerdown still has the unconditional tile-return "
        "gate — clicking any tile blocks pan. Owner P1-3: 'nejde posouvat'. "
        "Fix: on tile pointerdown, track movement and treat as pan if moved "
        ">5px before pointerup (suppress tile click on real drag)."
    )


def test_pan_state_carries_movement_threshold_v1() -> None:
    """Sanity: the fix should introduce a movement-threshold check so pan
    coexists with tile-click semantics."""
    src = MI.read_text(encoding="utf-8")
    # Look for either a threshold constant or `Math.abs` comparison in
    # pointermove/up — the shape a movement-threshold check takes.
    has_threshold = bool(
        re.search(r"(PAN_THRESHOLD|panStarted|movedPast|moveThreshold|drag_threshold)", src)
        or re.search(r"Math\.hypot|Math\.abs\(dx\)|Math\.max\(Math\.abs", src)
    )
    assert has_threshold, (
        "no movement-threshold logic in map_interact.js — pan-vs-click needs "
        "distance-based disambiguation to work when starting from a tile."
    )
