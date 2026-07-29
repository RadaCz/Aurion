"""Apply the PLAYED-world profile onto a game workdir (not golden baseline DEFAULTS).

Human launch paths (`AURION.cmd play` → serve_and_smoke, autoplayers) must share one
function so dungeon/key/hero/research hooks stay ON where a player actually plays,
while golden worlds that never call this stay byte-stable on world_config DEFAULTS.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Union

PathLike = Union[str, Path]


def _enable_allow_gear_equip(workdir: Path) -> None:
    """D2A (2026-07-29): the EQUIP_GEAR gate at tick_runner.py:10588 reads
    `world.get("params", {}).get("allow_gear_equip", False)` and, combined
    with a strict-mode check that no code path ever sets to True, defaults
    off. In practice today the strict branch never fires so equip works;
    this write is belt-and-suspenders so the intent is explicit — if any
    dev ever flips world.strict=True, gear stays reachable.

    Not a VS1 gate (traced 2026-07-29 owner brief: no config surface, no
    VS1 launcher branch consults it) — safe to enable in the played
    profile.
    """
    import json as _json
    world_path = workdir / "world.json"
    if not world_path.exists():
        return  # init_workdir will set defaults; no world to patch.
    try:
        doc = _json.loads(world_path.read_text(encoding="utf-8"))
    except (OSError, _json.JSONDecodeError, UnicodeDecodeError):
        return
    if not isinstance(doc, dict):
        return
    params = doc.get("params") if isinstance(doc.get("params"), dict) else {}
    if not isinstance(params, dict):
        params = {}
    if params.get("allow_gear_equip") is True:
        return  # idempotent; don't rewrite when already enabled.
    params["allow_gear_equip"] = True
    doc["params"] = params
    world_path.write_text(
        _json.dumps(doc, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def apply_played_world_profile(workdir: PathLike) -> Dict[str, Any]:
    """Mutate workdir world_config (+ ux_config + VS1) for human play. Returns loaded cfg."""
    from game.mvp.world_config import load_world_config, save_world_config

    gwd = Path(workdir)
    cfg = load_world_config(str(gwd))
    if not isinstance(cfg, dict):
        cfg = {}

    dng = cfg.get("dungeon") if isinstance(cfg.get("dungeon"), dict) else {}
    dng["run_enabled"] = True
    dng["hero_model_enabled"] = True
    cfg["dungeon"] = dng

    pve = cfg.get("pve") if isinstance(cfg.get("pve"), dict) else {}
    pve["require_dungeon_key"] = True
    cfg["pve"] = pve

    research = cfg.get("research") if isinstance(cfg.get("research"), dict) else {}
    research["enable_effect_hooks"] = True
    cfg["research"] = research

    save_world_config(str(gwd), cfg)

    _enable_allow_gear_equip(gwd)

    (gwd / "ux_config.json").write_text(
        json.dumps(
            {
                "schema": "ux_config_v1",
                "enable": {"onboarding_objectives": True, "quest_rewards": True},
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    from tools.enable_vertical_slice_v1 import enable_vs1

    enable_vs1(str(gwd))
    return load_world_config(str(gwd))


def played_world_json_flags(workdir: PathLike) -> Dict[str, bool]:
    """D2A: params.allow_gear_equip lives on world.json (not world_config).
    Small reader so guard tests can assert the flag stuck.
    """
    import json as _json
    p = Path(workdir) / "world.json"
    if not p.exists():
        return {"allow_gear_equip": False}
    try:
        doc = _json.loads(p.read_text(encoding="utf-8"))
    except (OSError, _json.JSONDecodeError, UnicodeDecodeError):
        return {"allow_gear_equip": False}
    if not isinstance(doc, dict):
        return {"allow_gear_equip": False}
    params = doc.get("params") if isinstance(doc.get("params"), dict) else {}
    return {"allow_gear_equip": bool(params.get("allow_gear_equip"))}


def played_profile_flags(cfg: Dict[str, Any]) -> Dict[str, bool]:
    """Extract the flags a guard asserts after apply_played_world_profile."""
    dng = cfg.get("dungeon") if isinstance(cfg.get("dungeon"), dict) else {}
    pve = cfg.get("pve") if isinstance(cfg.get("pve"), dict) else {}
    research = cfg.get("research") if isinstance(cfg.get("research"), dict) else {}
    vs = cfg.get("vertical_slice") if isinstance(cfg.get("vertical_slice"), dict) else {}
    return {
        "run_enabled": bool(dng.get("run_enabled")),
        "hero_model_enabled": bool(dng.get("hero_model_enabled")),
        "require_dungeon_key": bool(pve.get("require_dungeon_key")),
        "enable_effect_hooks": bool(research.get("enable_effect_hooks")),
        "vs1_enabled": bool(vs.get("enabled")),
    }
