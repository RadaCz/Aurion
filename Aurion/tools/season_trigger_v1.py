from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps
from game.mvp.world_config import load_world_config
from tools.season_end_v1 import run_season_end


def _read_json(path: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    if not path.exists():
        return dict(default)
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return dict(default)
    if not isinstance(obj, dict):
        return dict(default)
    return obj


def _write_json(path: Path, doc: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")


def maybe_trigger_season_end(*, workdir: str) -> Dict[str, Any]:
    """Trigger Season End SSOT if end conditions are met.

    This is an OPS tool, not a tick mutation. It evaluates SSOT conditions
    deterministically from TRUTH docs and then calls tools/season_end_v1.

    End conditions (WORLD v1 defaults):
      - tick >= season.length_ticks (from world.json season or season_ruleset.json)
      - OR alliance scoreboard top score >= season.victory.target_score (config)
    """
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)

    world = _read_json(wd / "world.json", {"schema": "world_v0", "tick": 0, "params": {}, "season": {}})
    if bool(world.get("frozen")):
        rep = {"ok": True, "triggered": False, "reason": "world_frozen"}
        _write_json(ops / "season_trigger_report.json", rep)
        return rep

    tick = int(world.get("tick") or 0)

    # Determine effective season length.
    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    season_len = int(season.get("length_ticks") or 0)
    season_start = int(season.get("start_tick") or 0)
    season_ruleset = _read_json(wd / "season_ruleset.json", {})
    if isinstance(season_ruleset, dict):
        rs_len = int(season_ruleset.get("length_ticks") or 0)
        if rs_len > 0:
            season_len = rs_len

    cfg = load_world_config(str(wd))
    season_cfg = cfg.get("season") if isinstance(cfg.get("season"), dict) else {}
    victory = season_cfg.get("victory") if isinstance(season_cfg.get("victory"), dict) else {}
    target_score = int(victory.get("target_score") or 0)

    season_tick = int(tick - season_start)

    # Scoreboard is computed by season_end tool; we use same SSOT scoring.
    # To avoid double-implementation drift, we call season_end only when threshold is hit.
    cond_tick = (season_len > 0 and season_tick >= int(season_len))
    cond_score = False
    if target_score > 0:
        # Use same scoring logic as season_end_v1 (alliances + villages snapshot).
        from tools.season_end_v1 import _score_alliances

        scoreboard = _score_alliances(wd)
        top = int(scoreboard[0].get("score") or 0) if scoreboard else 0
        cond_score = top >= int(target_score)

    if not (cond_tick or cond_score):
        rep = {"ok": True, "triggered": False, "reason": "not_reached", "tick": tick, "season_tick": season_tick}
        _write_json(ops / "season_trigger_report.json", rep)
        return rep

    reason = "tick_boundary" if cond_tick else "victory_score"
    end_rep = run_season_end(workdir=str(wd), reason=reason)
    rep = {"ok": bool(end_rep.get("ok")), "triggered": True, "reason": reason, "season_end": end_rep}
    _write_json(ops / "season_trigger_report.json", rep)
    return rep


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ns = ap.parse_args(argv)
    rep = maybe_trigger_season_end(workdir=str(ns.workdir))
    return 0 if rep.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
