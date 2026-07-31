"""Retaliation forecast — player-facing projection of the NEXT
ignored-strike's cost.

Owner strengthen 2026-07-30 (Phase 1 legibility): "Fáze 1 není hotová,
dokud hráč ty stakes NEVIDÍ přicházet." Stakes escalate cleanly in
retaliation_damage_v1's bands but the player can't ANTICIPATE the
next hit unless the projection is on-screen. This module derives
that projection from the same config the damage module reads, so the
forecast and the actual application can never disagree.

Emitted as `status.retaliation_forecast`:
  {
    "schema": "retaliation_forecast_v1",
    "strikes_absorbed": <int>,          # per-player count so far
    "next_strike_number": <int>,        # this is strike N if it hits
    "next_strike": {
      "buildings": <int>,               # max levels down under the band
      "resource_siphon_pct": <int>,     # % of stored resources drained
      "band_label": "tutorial mercy" | "raiders came back" | "beatdown"
    },
    "prep_options": [
      {"kind": "patrol", "hint_key": "..."},
      {"kind": "recall_troops", "hint_key": "..."},
      {"kind": "wall", "hint_key": "..."}
    ]
  }

Deterministic, projection-only, no state mutation.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional


CONFIG_PATH = ("game", "content", "threat", "retaliation_damage_v1.json")
STATE_KEY = "retaliation_damage"
STRIKE_COUNT_KEY = "strike_count_by_player"


_BAND_LABEL_KEYS = {
    1: "threat.forecast.band.mercy",
    2: "threat.forecast.band.escalating",
    3: "threat.forecast.band.beatdown",
}


def _load_config(repo_root: Path) -> Dict[str, Any]:
    p = Path(repo_root)
    for seg in CONFIG_PATH:
        p = p / seg
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as _e:
        return {"enabled": False, "escalation": {"bands": []}}
    if not isinstance(obj, dict):
        return {"enabled": False, "escalation": {"bands": []}}
    return obj


def _pick_band(cfg: Dict[str, Any], strike_count: int) -> Optional[Dict[str, Any]]:
    esc = cfg.get("escalation") if isinstance(cfg.get("escalation"), dict) else {}
    bands = esc.get("bands") if isinstance(esc.get("bands"), list) else []
    for b in bands:
        if not isinstance(b, dict):
            continue
        lo = int(b.get("strike_from") or 1)
        hi = int(b.get("strike_to") or lo)
        if lo <= int(strike_count) <= hi:
            return b
    return None


def build_retaliation_forecast(
    *,
    world: Dict[str, Any],
    player_id: str,
    repo_root: Path,
) -> Optional[Dict[str, Any]]:
    """Return the forecast dict for `player_id`, or None if the module
    is disabled / no config available."""
    cfg = _load_config(repo_root)
    if not bool(cfg.get("enabled", False)):
        return None

    rd = world.get(STATE_KEY) if isinstance(world.get(STATE_KEY), dict) else {}
    strike_counts = rd.get(STRIKE_COUNT_KEY) if isinstance(rd.get(STRIKE_COUNT_KEY), dict) else {}
    absorbed = int(strike_counts.get(str(player_id)) or 0)
    next_n = absorbed + 1

    band = _pick_band(cfg, next_n)
    if not band:
        return None

    siphon_bp = int(band.get("resource_siphon_bp_of_defender") or 0)
    band_label_key = _BAND_LABEL_KEYS.get(min(next_n, 3), _BAND_LABEL_KEYS[3])

    return {
        "schema": "retaliation_forecast_v1",
        "strikes_absorbed": int(absorbed),
        "next_strike_number": int(next_n),
        "next_strike": {
            "buildings": int(band.get("max_downgrades") or 0),
            "resource_siphon_pct": int(siphon_bp // 100),
            "band_label_key": band_label_key,
        },
        # Player-actionable prep. Hints are i18n keys; the client renders
        # them as prep chips next to the incoming-threat row.
        "prep_options": [
            {"kind": "patrol", "hint_key": "threat.forecast.prep.patrol"},
            {"kind": "recall_troops", "hint_key": "threat.forecast.prep.recall"},
            {"kind": "wall", "hint_key": "threat.forecast.prep.wall"},
        ],
    }
