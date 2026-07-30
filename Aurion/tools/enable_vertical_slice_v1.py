from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps


def unhide_vs_surfaces(workdir: str, *surfaces: str) -> Path:
    """Expose VS1-hidden API surfaces for contract/e2e tests (ops-only)."""
    wd = Path(workdir)
    cfg_path = wd / "world_config.json"
    cfg = _load_json(cfg_path)
    vs = cfg.get("vertical_slice")
    if not isinstance(vs, dict):
        vs = {}
    ui_hide = vs.get("ui_hide")
    if not isinstance(ui_hide, dict):
        ui_hide = {}
    for key in surfaces:
        ui_hide[str(key)] = False
    vs["ui_hide"] = ui_hide
    cfg["vertical_slice"] = vs
    wd.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(canonical_dumps(cfg), encoding="utf-8")
    return cfg_path


def enable_vs1(workdir: str) -> Path:
    """Enable VS1 feature gating in a workdir's world_config.json.

    This is an ops-layer change only: it affects UI/API exposure, not truth semantics.
    Returns the path to the written config.
    """
    wd = Path(workdir)
    cfg_path = wd / "world_config.json"
    cfg = _load_json(cfg_path)

    vs = cfg.get("vertical_slice")
    if not isinstance(vs, dict):
        vs = {}
    vs["enabled"] = True
    vs["profile"] = "vs1"
    ui_hide = vs.get("ui_hide")
    if not isinstance(ui_hide, dict):
        ui_hide = {}
    ui_hide.setdefault("dao", True)
    ui_hide.setdefault("wallet", True)
    ui_hide.setdefault("shop", True)
    # Owner decision 2026-07-17 ("research unhide ano, kontrakt čl. 8
    # platí"): research is a backbone article (GAME_CONTRACT.md art. 8) and
    # must be reachable on the launcher world — VS1 hid it, which made
    # art. 8 A unverifiable for three audit iterations. Forced (not
    # setdefault) so existing persistent worlds heal on the next launcher
    # start. Act-based progression gating (unlocks after first combat)
    # still applies.
    ui_hide["research"] = False
    ui_hide.setdefault("mafia", True)
    # Owner decision 2026-07-22: the game's Studio CTA is out of scope for the
    # player-facing slice (PRODUCT_TRUTH: Studio is a separate product). Hide it
    # through the same VS mechanism rather than deleting the element — the testid /
    # monetization code stay intact and one flag brings it back if Studio returns
    # to scope. setdefault so an explicit per-world override still wins.
    ui_hide.setdefault("studio", True)
    # Phase E (owner brief 2026-07-29): MMO / endgame surfaces are out of
    # scope for the solo player slice. Gate here rather than delete — one
    # flag flip per key restores them if scope returns. Server-side
    # status_cli omits the whole surface object from status when the
    # matching ui_hide is True; client renderers (attention.js / kingdom_
    # hub.js / coach.js) already `||null`-guard, so a missing surface is
    # a clean render skip, not an exception.
    ui_hide.setdefault("alliance", True)                # already gated hardcoded in shell_rails.js; codify.
    ui_hide.setdefault("alliance_season_surface", True)
    ui_hide.setdefault("season", True)                  # top-level season pill / hud surfaces.
    ui_hide.setdefault("mafia_surface", True)           # separate object from `mafia`; both hidden.
    ui_hide.setdefault("governance_surface", True)
    ui_hide.setdefault("social_surface", True)
    ui_hide.setdefault("midgame_surface", True)
    ui_hide.setdefault("retention_surface", True)
    ui_hide.setdefault("content_arc", True)
    # Phase E also closes the D1d owner-gated fork: 23 tiered unit
    # blueprints (bp/unit_sword_t{1..3}, spear_t{2,3}, archer_t{1..3},
    # skirmisher_t{1..3}, light_cav_t{1..3}, heavy_cav_t{1..3},
    # ram_t{1..3}, catapult_t{1..3}) are dead content — no drop-table
    # mints them, no craft menu surfaces them. Gate confirms the state
    # explicitly so a future drop-table edit that grants one silently
    # trips the guard test that reads this flag.
    ui_hide.setdefault("tiered_unit_blueprints", True)
    vs["ui_hide"] = ui_hide
    cfg["vertical_slice"] = vs

    vill = cfg.get("villagers")
    if not isinstance(vill, dict):
        vill = {}
    vill["enabled"] = True
    cfg["villagers"] = vill

    wd.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(canonical_dumps(cfg), encoding="utf-8")
    return cfg_path


def _load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print('[OPS_WARN] tools swallowed exception', str(e))
        return {}
    return obj if isinstance(obj, dict) else {}


def main() -> int:
    ap = argparse.ArgumentParser(description="Enable Vertical Slice 1.0 flags in a workdir world_config.json")
    ap.add_argument("--workdir", required=True, help="Path to workdir (contains world_config.json)")
    args = ap.parse_args()

    cfg_path = enable_vs1(args.workdir)
    print(f"OK: wrote {cfg_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
