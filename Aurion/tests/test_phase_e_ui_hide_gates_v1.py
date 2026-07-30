"""LOCK (Phase E, 2026-07-30) — MMO/endgame surfaces + dead tiered unit
blueprints are gated by vertical_slice.ui_hide (owner brief 2026-07-29).

Two invariants:

  1. enable_vs1() seeds every Phase-E ui_hide key. If a future edit
     removes one silently, the surface leaks back into the solo player
     slice.

  2. Only `bp/unit_spear_t1` is minted by shipped code (starter items +
     onboarding rewards). The other 23 tiered unit blueprints (sword_t*,
     spear_t2/t3, archer_t*, skirmisher_t*, light_cav_t*, heavy_cav_t*,
     ram_t*, catapult_t*) are dead content — recipes exist, no mint
     path grants them. This lock CODIFIES that state; a future drop
     table or reward edit that mints one of them trips here.

Reason to codify (not delete): scope may return post-VS1. Deleting the
recipe file destroys the crafting authoring; leaving them + flag +
lock is the reversible choice.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


# ─────────────────────────────────────────────────────────────────
# Invariant 1: enable_vs1() seeds every Phase-E ui_hide key.
# ─────────────────────────────────────────────────────────────────

PHASE_E_UI_HIDE_KEYS = (
    "alliance",
    "alliance_season_surface",
    "season",
    "mafia_surface",
    "governance_surface",
    "social_surface",
    "midgame_surface",
    "retention_surface",
    "content_arc",
    "tiered_unit_blueprints",
)


def test_enable_vs1_seeds_every_phase_e_ui_hide_key_v1(tmp_path: Path) -> None:
    from tools.enable_vertical_slice_v1 import enable_vs1

    wd = tmp_path / "vs1_e"
    enable_vs1(str(wd))
    cfg = json.loads((wd / "world_config.json").read_text(encoding="utf-8"))
    ui_hide = ((cfg.get("vertical_slice") or {}).get("ui_hide") or {})

    missing = [k for k in PHASE_E_UI_HIDE_KEYS if ui_hide.get(k) is not True]
    assert not missing, (
        f"PHASE E REGRESSION: enable_vs1 no longer seeds {missing} = True. "
        f"Owner brief 2026-07-29: MMO/endgame surfaces + dead tiered "
        f"blueprints must default-hidden in VS1. Restore the setdefaults "
        f"in tools/enable_vertical_slice_v1.py."
    )


def test_unhide_vs_surfaces_can_reverse_phase_e_gates_v1(tmp_path: Path) -> None:
    """Contract tests probing an E-gated surface must be able to un-hide
    it via ensure_vs1_contract_surfaces / unhide_vs_surfaces. Regression
    check that the flip mechanism still writes False into ui_hide."""
    from tools.enable_vertical_slice_v1 import enable_vs1, unhide_vs_surfaces

    wd = tmp_path / "vs1_e_unhide"
    enable_vs1(str(wd))
    unhide_vs_surfaces(str(wd), "social_surface", "governance_surface")
    cfg = json.loads((wd / "world_config.json").read_text(encoding="utf-8"))
    ui_hide = ((cfg.get("vertical_slice") or {}).get("ui_hide") or {})
    assert ui_hide.get("social_surface") is False
    assert ui_hide.get("governance_surface") is False
    # Un-touched keys stay hidden.
    assert ui_hide.get("midgame_surface") is True


# ─────────────────────────────────────────────────────────────────
# Invariant 2: dead tiered unit blueprints have no shipped mint path.
# ─────────────────────────────────────────────────────────────────

DEAD_TIERED_UNIT_BLUEPRINTS = tuple(
    f"bp/unit_{kind}_t{tier}"
    for kind, tiers in (
        ("sword",     (1, 2, 3)),
        ("spear",     (2, 3)),        # t1 is the LIVE starter, excluded.
        ("archer",    (1, 2, 3)),
        ("skirmisher",(1, 2, 3)),
        ("light_cav", (1, 2, 3)),
        ("heavy_cav", (1, 2, 3)),
        ("ram",       (1, 2, 3)),
        ("catapult",  (1, 2, 3)),
    )
    for tier in tiers
)


def _scan_files_for_pattern(paths, pattern: str) -> list[tuple[str, int, str]]:
    """Return (relpath, lineno, line_text) for every match. Skips comments."""
    rx = re.compile(pattern)
    hits: list[tuple[str, int, str]] = []
    for p in paths:
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith("//"):
                continue
            if rx.search(line):
                hits.append((str(p.relative_to(ROOT)).replace("\\", "/"), i, stripped[:200]))
    return hits


def test_dead_tiered_blueprints_have_no_mint_path_v1() -> None:
    """No shipped code path (excluding recipes/authoring, tests, tools,
    reports, and this lock) may mint any of the 23 dead tiered unit
    blueprints. `bp/unit_spear_t1` is the LIVE starter; every other
    tiered blueprint is dead content until scope returns.
    """
    # Search runtime code only; recipes JSON is authoring, not a mint.
    scan_roots = [
        ROOT / "game" / "mvp",
        ROOT / "clients" / "game_api",
        ROOT / "game" / "content" / "ux",  # onboarding_rewards
    ]
    files: list[Path] = []
    for r in scan_roots:
        if r.is_dir():
            for p in r.rglob("*.py"):
                files.append(p)
            for p in r.rglob("*.json"):
                # Skip the recipes JSON — recipes are authoring, not a mint;
                # a bp only becomes "minted" when written into a player's
                # items via add_items / a reward table.
                if p.name == "unitgear_recipes_v1.json":
                    continue
                files.append(p)

    hits: list[tuple[str, int, str]] = []
    for bp in DEAD_TIERED_UNIT_BLUEPRINTS:
        # Word-boundary match on the exact bp id.
        pattern = re.escape(bp) + r"\b"
        hits.extend(_scan_files_for_pattern(files, pattern))

    assert not hits, (
        f"PHASE E DEAD-BLUEPRINT MINT LEAK: shipped code now references "
        f"{len(hits)} dead tiered unit blueprint(s). Owner brief 2026-07-29: "
        f"only bp/unit_spear_t1 has a live mint path; the 23 others must "
        f"stay recipe-only until scope returns.\n\nFirst offenders:\n" +
        "\n".join(f"  {p}:{ln}  {txt}" for (p, ln, txt) in hits[:10])
    )


def test_live_starter_blueprint_still_ships_v1() -> None:
    """Positive control: the ONE live tiered blueprint (`bp/unit_spear_t1`,
    granted by REGISTER_STARTER_ITEMS + onboarding step_first_expedition)
    must still be minted somewhere. If nothing mints it, onboarding
    breaks — check what removed it before landing that edit.
    """
    scan = [
        ROOT / "game" / "mvp" / "tick_runner.py",
        ROOT / "game" / "content" / "ux" / "onboarding_rewards_v1.json",
    ]
    for p in scan:
        assert p.exists(), f"expected {p} to exist"
        text = p.read_text(encoding="utf-8")
        if "bp/unit_spear_t1" in text:
            return
    raise AssertionError(
        "PHASE E POSITIVE-CONTROL FAIL: bp/unit_spear_t1 no longer minted "
        "by tick_runner.REGISTER_STARTER_ITEMS or onboarding_rewards_v1. "
        "Onboarding's forge/equip loop depends on this starter blueprint."
    )
