from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("UI_VIEWS_READ_JSON_FAILED") from e
    return obj if isinstance(obj, dict) else {}


def write_ui_views(workdir: str, *, world: Dict[str, Any], players: Dict[str, Any], villages: Dict[str, Any]) -> None:
    """Write a client-facing UX snapshot.

    OPS-only: does not change truth. Intended for a thin web UI.
    """
    wd = Path(workdir)
    out_dir = wd / "ui"
    out_dir.mkdir(parents=True, exist_ok=True)

    tick = int(world.get("tick", 0) or 0)
    stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
    per = stats.get("per_player") if isinstance(stats.get("per_player"), dict) else {}

    pmap = players.get("players") if isinstance(players.get("players"), dict) else {}
    vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}

    out_players: List[Dict[str, Any]] = []
    for pid, pdoc in sorted(pmap.items(), key=lambda kv: kv[0]):
        if not isinstance(pdoc, dict):
            continue
        pid_s = str(pid)
        ux = pdoc.get("ux") if isinstance(pdoc.get("ux"), dict) else {}
        onboarding = ux.get("onboarding") if isinstance(ux.get("onboarding"), dict) else {}
        objectives = ux.get("objectives") if isinstance(ux.get("objectives"), dict) else {}
        flags = pdoc.get("ux_flags") if isinstance(pdoc.get("ux_flags"), dict) else {}

        # primary village snapshot (first by id)
        owned: List[tuple[str, Dict[str, Any]]] = []
        for vid, vv in vmap.items():
            if isinstance(vv, dict) and str(vv.get("owner_id") or "") == pid_s:
                owned.append((str(vid), vv))
        owned = sorted(owned, key=lambda t: t[0])
        pv = owned[0][1] if owned else {}
        pv_build = pv.get("buildings") if isinstance(pv.get("buildings"), dict) else {}
        pv_troops = pv.get("troops") if isinstance(pv.get("troops"), dict) else {}
        pv_res = pv.get("resources") if isinstance(pv.get("resources"), dict) else {}

        out_players.append({
            "player_id": pid_s,
            "nickname": str(pdoc.get("nickname") or ""),
            "tick": int(tick),
            "ux": {
                "onboarding": {str(k): onboarding.get(k) for k in sorted(onboarding.keys(), key=lambda x: str(x))},
                "objectives": {str(k): objectives.get(k) for k in sorted(objectives.keys(), key=lambda x: str(x))},
                "flags": {str(k): flags.get(k) for k in sorted(flags.keys(), key=lambda x: str(x))},
            },
            "primary_village": {
                "village_id": str(owned[0][0]) if owned else "",
                "x": int(pv.get("x", 0) or 0) if isinstance(pv, dict) else 0,
                "y": int(pv.get("y", 0) or 0) if isinstance(pv, dict) else 0,
                "resources": {str(k): int(pv_res.get(k) or 0) for k in sorted(pv_res.keys(), key=lambda x: str(x))},
                "troops": {str(k): int(pv_troops.get(k) or 0) for k in sorted(pv_troops.keys(), key=lambda x: str(x))},
                "buildings": {str(k): int(pv_build.get(k) or 0) for k in sorted(pv_build.keys(), key=lambda x: str(x))},
            },
            "metrics": {str(k): int((per.get(pid_s, {}) if isinstance(per.get(pid_s), dict) else {}).get(k) or 0) for k in sorted((per.get(pid_s, {}) if isinstance(per.get(pid_s), dict) else {}).keys(), key=lambda x: str(x))},
        })

    view = {
        "schema": "ui_views_v1",
        "tick": int(tick),
        "players": out_players,
    }

    tmp = out_dir / "ux_views_v1.json.tmp"
    out = out_dir / "ux_views_v1.json"
    tmp.write_text(canonical_dumps(view), encoding="utf-8")
    tmp.replace(out)
